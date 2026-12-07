"""Pemeriksaan jalur upload video (Prima) tanpa bobot model: detector bola diganti versi palsu.

Yang diuji: posisi bola hanya dari deteksi asli (tanpa extrapolasi), penyimpanan hasil atomik,
kegagalan simpan diteruskan sampai status job, capture video dilepas saat error, dan catatan waktu per tahap.
"""

import importlib
import json
import os
import shutil
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch

import cv2
import numpy as np

from app.core.config import settings
from app.services.analysis_service import analysis_service
from app.services.job_service import JobService

vs_mod = importlib.import_module("app.services.video_service")


def write_video(path, n_frames=30, fps=30.0, size=(128, 72)):
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), fps, size)
    for i in range(n_frames):
        writer.write(np.full((size[1], size[0], 3), (i * 7) % 255, np.uint8))
    writer.release()


class ScriptedDetector:
    """detect() mengembalikan posisi sesuai daftar; None = bola tidak terdeteksi pada frame itu."""

    def __init__(self, positions):
        self.positions = list(positions)
        self.calls = 0

    def detect(self, frame):
        pos = self.positions[self.calls] if self.calls < len(self.positions) else None
        self.calls += 1
        return None if pos is None else (float(pos[0]), float(pos[1]), 1.0)


class ExplodingDetector:
    def detect(self, frame):
        raise RuntimeError("detector gagal")


class VideoUploadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.results_dir = os.path.join(self.tmp, "results")
        os.makedirs(self.results_dir)
        self._patches = [
            patch.object(settings, "RESULTS_DIR", self.results_dir),
            patch.object(settings, "VIDEO_COURT_AUTO", False),
            patch.object(settings, "VIDEO_BOUNCE", "repo"),
            patch.object(settings, "KEEP_UPLOADS", True),
        ]
        for p in self._patches:
            p.start()
        analysis_service._memory_cache.clear()
        self.service = vs_mod.VideoService()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        analysis_service._memory_cache.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make_video(self, n_frames=30, size=(128, 72)):
        path = os.path.join(self.tmp, f"{uuid.uuid4()}.avi")
        write_video(path, n_frames=n_frames, size=size)
        return path

    def use_detector(self, detector):
        return patch.object(vs_mod.VideoService, "_make_detector",
                            lambda self, warnings: (detector, "fake", None))

    def test_trajectory_contains_only_real_detections(self):
        positions = [(10.0 + 4 * i, 40.0) for i in range(10)]  # bola hilang setelah frame ke-10
        with self.use_detector(ScriptedDetector(positions)):
            res = self.service.process_video(self.make_video(30))
        self.assertEqual(res.pipeline["frames_with_ball"], 10)
        self.assertEqual(len(res.trajectory_sample), 10)
        self.assertTrue(all(p.frame_idx < 10 for p in res.trajectory_sample))
        self.assertTrue(res.pipeline["gap_fill"].startswith("none"))

    def test_result_saved_atomically_and_readable_after_cache_reset(self):
        with self.use_detector(ScriptedDetector([(20.0, 30.0)] * 5)):
            res = self.service.process_video(self.make_video(20), original_filename="rally A.mp4")
        self.assertEqual(sorted(os.listdir(self.results_dir)), [f"{res.video_id}.json"])
        analysis_service._memory_cache.clear()  # seperti server baru dijalankan ulang
        again = analysis_service.get_result(res.video_id)
        self.assertIsNotNone(again)
        self.assertEqual(again.pipeline["original_filename"], "rally A.mp4")

    def test_corrupt_json_is_not_returned_as_result(self):
        bad_id = str(uuid.uuid4())
        with open(os.path.join(self.results_dir, f"{bad_id}.json"), "w", encoding="utf-8") as f:
            f.write('{"video_id": "setengah')
        self.assertIsNone(analysis_service.get_result(bad_id))

    def test_save_rejects_unsafe_video_id(self):
        with self.use_detector(ScriptedDetector([])):
            res = self.service.process_video(self.make_video(5))
        bad = res.model_copy(update={"video_id": "../keluar"})
        with self.assertRaises(ValueError):
            analysis_service.save_result(bad)

    def test_save_failure_is_raised_and_not_cached(self):
        blocker = os.path.join(self.tmp, "bukan_folder")
        open(blocker, "w").close()
        video = self.make_video(10)
        video_id = os.path.splitext(os.path.basename(video))[0]
        with patch.object(settings, "RESULTS_DIR", blocker), self.use_detector(ScriptedDetector([])):
            with self.assertRaises(OSError):
                self.service.process_video(video)
        self.assertNotIn(video_id, analysis_service._memory_cache)

    def test_job_reports_failed_when_result_cannot_be_saved(self):
        blocker = os.path.join(self.tmp, "bukan_folder")
        open(blocker, "w").close()
        jobs = JobService()
        with patch.object(settings, "RESULTS_DIR", blocker), self.use_detector(ScriptedDetector([])), \
                self.assertLogs("app.services.job_service", level="ERROR") as logs:
            status = jobs.submit(self.make_video(10), "x.mp4", None)
            deadline = time.time() + 30
            while time.time() < deadline:
                status = jobs.get(status.job_id)
                if status.status in ("done", "failed"):
                    break
                time.sleep(0.05)
        self.assertEqual(status.status, "failed")
        self.assertIn("gagal", logs.output[0])  # traceback masuk log, bukan dicetak ke layar tes
        self.assertTrue(status.error)

    def test_capture_released_when_detector_fails(self):
        released = []
        real_capture = cv2.VideoCapture

        class TrackedCapture:
            """Pembungkus (bukan subclass): subclass cv2.VideoCapture bisa bikin segfault di OpenCV 5."""

            def __init__(self, *args, **kwargs):
                self._cap = real_capture(*args, **kwargs)

            def release(self):
                released.append(True)
                self._cap.release()

            def __getattr__(self, name):
                return getattr(self._cap, name)

        with patch.object(vs_mod.cv2, "VideoCapture", TrackedCapture), self.use_detector(ExplodingDetector()):
            with self.assertRaises(RuntimeError):
                self.service.process_video(self.make_video(10))
        self.assertTrue(released)

    # Satu pantulan: bola turun lalu naik lagi, titik terendah di layar (y terbesar) pada frame 15.
    BOUNCE_TRACK = [(200.0 + 6 * i, 300.0 - abs(i - 15) * 8.0) for i in range(31)]
    MANUAL_CORNERS = [(150.0, 100.0), (490.0, 100.0), (600.0, 340.0), (40.0, 340.0)]

    def test_guessed_calibration_leaves_court_fields_null(self):
        with self.use_detector(ScriptedDetector(self.BOUNCE_TRACK)):
            res = self.service.process_video(self.make_video(31, size=(640, 360)))
        self.assertEqual(res.pipeline["calibration"], "default_perspective")
        self.assertFalse(res.pipeline["court_reliable"])
        self.assertGreaterEqual(len(res.bounces), 1)
        for b in res.bounces:
            self.assertIsNone(b.is_in)
            self.assertIsNone(b.court_coord)
            self.assertIsNone(b.speed_kmh)
            self.assertIsNone(b.distance_to_line_cm)
            self.assertIsNotNone(b.pixel_coord)  # posisi piksel tetap ada
        self.assertIsNone(res.summary.in_count)
        self.assertIsNone(res.summary.out_count)
        self.assertIsNone(res.summary.in_percentage)
        self.assertTrue(all(p.court is None for p in res.trajectory_sample))

    def test_manual_calibration_fills_court_fields(self):
        with self.use_detector(ScriptedDetector(self.BOUNCE_TRACK)):
            res = self.service.process_video(self.make_video(31, size=(640, 360)),
                                             custom_corners=self.MANUAL_CORNERS)
        self.assertEqual(res.pipeline["calibration"], "manual_corners")
        self.assertTrue(res.pipeline["court_reliable"])
        self.assertGreaterEqual(len(res.bounces), 1)
        self.assertIsNotNone(res.bounces[0].is_in)
        self.assertIsNotNone(res.bounces[0].court_coord)
        self.assertIsNotNone(res.summary.in_count)
        self.assertTrue(all(p.court is not None for p in res.trajectory_sample))

    def test_pipeline_records_stage_timings(self):
        with self.use_detector(ScriptedDetector([(20.0, 30.0)] * 15)):
            res = self.service.process_video(self.make_video(15))
        p = res.pipeline
        expected = {"court_calibration", "model_load", "ball_detection", "video_decode_other",
                    "bounce_detection", "postprocess"}
        self.assertEqual(set(p["timings_s"]), expected)
        self.assertAlmostEqual(sum(p["timings_s"].values()), p["processing_seconds"], delta=0.5)
        self.assertEqual(p["timestamp_resolution_s"], round(1.0 / res.fps, 4))
        self.assertIsNotNone(p["processing_to_video_ratio"])
        json.loads(res.model_dump_json())  # tetap bisa diserialisasi


if __name__ == "__main__":
    unittest.main()
