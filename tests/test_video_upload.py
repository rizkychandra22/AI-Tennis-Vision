"""Pemeriksaan jalur upload video (Prima) tanpa bobot model: detector bola diganti versi palsu.

Yang diuji: posisi bola hanya dari deteksi asli (tanpa extrapolasi), penyimpanan hasil atomik,
kegagalan simpan diteruskan sampai status job, capture video dilepas saat error, dan catatan waktu per tahap.
"""

import importlib
import io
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

from fastapi import HTTPException

from app.api import analysis as analysis_api
from app.core.config import settings
from app.services.analysis_service import analysis_service
from app.services.job_service import JobService
from app.vision.court import CourtModel
from app.vision.hit_speed import avg_speed_kmh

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
            # tes lama pakai cara lama; speed pukulan->mantul diuji khusus di bawah
            patch.object(settings, "VIDEO_SPEED_METHOD", "instant_pre_bounce"),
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
        self.assertIsNone(res.pipeline["speed_method"])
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

    def alley_bounce_track(self):
        """Pantulan di lorong ganda kanan: di luar garis tunggal (4,115 m), di dalam garis ganda (5,485 m)."""
        court = CourtModel()
        court.set_homography_from_corners(self.MANUAL_CORNERS)
        px, py = court.court_to_pixel(5.0, 4.8)
        return [(px + 4.0 * (i - 15), py - abs(i - 15) * 6.0) for i in range(31)]

    def test_game_mode_changes_alley_bounce_decision(self):
        decisions = {}
        for mode in (None, "doubles"):
            with self.use_detector(ScriptedDetector(self.alley_bounce_track())):
                res = self.service.process_video(self.make_video(31, size=(640, 360)),
                                                 custom_corners=self.MANUAL_CORNERS, game_mode=mode)
            bounce = min(res.bounces, key=lambda b: abs(b.frame_idx - 15))
            decisions[res.pipeline["game_mode"]] = bounce.is_in
        self.assertEqual(decisions, {"singles": False, "doubles": True})  # default = singles

    def test_invalid_game_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            self.service.process_video(self.make_video(5), game_mode="tripel")
        upload_dir = os.path.join(self.tmp, "uploads")
        os.makedirs(upload_dir)

        class FakeUpload:  # cukup buat endpoint; game_mode dicek sebelum file dibaca
            filename = "x.mp4"
            file = io.BytesIO(b"bukan video")

        with patch.object(settings, "UPLOAD_DIR", upload_dir):
            with self.assertRaises(HTTPException) as ctx:
                analysis_api.create_analysis_job(file=FakeUpload(), calibration_corners=None, game_mode="tripel")
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("game_mode", ctx.exception.detail)
        self.assertEqual(os.listdir(upload_dir), [])  # ditolak sebelum file disimpan
        self.assertEqual(analysis_api._parse_game_mode("DOUBLES"), "doubles")
        self.assertIsNone(analysis_api._parse_game_mode(""))

    # ---------------- speed rata-rata pukulan -> mantul ----------------
    # Bola dipukul pemain jauh (frame 5, sisi x<0), mantul di sisi dekat (frame 20, x>0). 30 fps -> 0,5 s.
    HIT_TRACK = [(300.0 + 2 * i, 300.0 - abs(i - 20) * 12.7) for i in range(31)]

    def use_hits(self, hit_frames, person_boxes):
        """hit_frames: list frame, atau dict frame -> skor model pukulan."""
        track = self.HIT_TRACK
        scores = hit_frames if isinstance(hit_frames, dict) else {f: 0.5 for f in hit_frames}

        class FakePersons:
            def detect(self, frame):
                return list(person_boxes)

        return (patch.object(settings, "VIDEO_SPEED_METHOD", "avg_hit_to_bounce"),
                patch.object(vs_mod.VideoService, "_detect_hits",
                             staticmethod(lambda tr: [(f, track[f][0], track[f][1], s) for f, s in scores.items()])),
                patch.object(vs_mod.VideoService, "_make_person_detector", staticmethod(lambda: FakePersons())))

    def run_hit_video(self, hit_frames, person_boxes):
        p1, p2, p3 = self.use_hits(hit_frames, person_boxes)
        with p1, p2, p3, self.use_detector(ScriptedDetector(self.HIT_TRACK)):
            return self.service.process_video(self.make_video(31, size=(640, 360)),
                                              custom_corners=self.MANUAL_CORNERS)

    def bounce_near(self, res, frame):
        return min(res.bounces, key=lambda b: abs(b.frame_idx - frame))

    def test_speed_is_average_from_hitter_feet_to_bounce(self):
        hx, hy = self.HIT_TRACK[5]
        box = (hx - 8, hy - 10, hx + 8, hy + 20)  # pemain jauh (kecil) di sekitar bola; kaki di (hx, hy + 20)
        res = self.run_hit_video([5], [box])
        bounce = self.bounce_near(res, 20)
        court = CourtModel()
        court.set_homography_from_corners(self.MANUAL_CORNERS)
        bx, by = self.HIT_TRACK[bounce.frame_idx]
        start, end = court.pixel_to_court(hx, hy + 20), court.pixel_to_court(bx, by)
        self.assertLess(start[0] * end[0], 0)  # sanity: tes ini memang nyebrang net
        expected = avg_speed_kmh(start, end, bounce.frame_idx - 5, res.fps)
        self.assertEqual(res.pipeline["speed_method"], "avg_hit_to_bounce")
        self.assertEqual(bounce.hit_frame_idx, 5)
        self.assertAlmostEqual(bounce.speed_kmh, round(expected, 1), places=1)
        self.assertEqual(res.pipeline["speed"]["hits_with_player"], 1)
        self.assertGreaterEqual(res.pipeline["speed"]["bounces_with_speed"], 1)

    def test_hit_without_player_nearby_gives_null_speed(self):
        far_box = (20.0, 300.0, 40.0, 340.0)  # orang jauh dari bola saat "pukulan"
        res = self.run_hit_video([5], [far_box])
        bounce = self.bounce_near(res, 20)
        self.assertEqual(res.pipeline["speed_method"], "avg_hit_to_bounce")
        self.assertIsNone(bounce.speed_kmh)
        self.assertIsNone(bounce.hit_frame_idx)
        self.assertIsNotNone(bounce.is_in)  # IN/OUT tetap ada, cuma speed yang kosong

    def test_false_hit_without_player_falls_back_to_real_hit(self):
        hx, hy = self.HIT_TRACK[5]
        box = (hx - 8, hy - 10, hx + 8, hy + 20)
        # 12 = pukulan palsu di tengah lintasan (0,27 s sebelum mantul) dengan skor LEBIH TINGGI -> dicoba dulu
        res = self.run_hit_video({5: 0.4, 12: 0.9}, [box])
        bounce = self.bounce_near(res, 20)
        self.assertEqual(bounce.hit_frame_idx, 5)
        self.assertIsNotNone(bounce.speed_kmh)

    def test_highest_scored_hit_wins_over_later_duplicate(self):
        # model "nembak" lagi 3 frame setelah pukulan asli (bola masih dekat pemain): skor lebih rendah -> kalah
        hx, hy = self.HIT_TRACK[5]
        box = (hx - 8, hy - 10, hx + 8, hy + 20)
        res = self.run_hit_video({5: 0.8, 8: 0.3}, [box])
        self.assertEqual(self.bounce_near(res, 20).hit_frame_idx, 5)

    def test_ball_not_crossing_net_gives_null_speed(self):
        # "pukulan" di frame 12 (bola sudah lewat net) oleh orang di sisi dekat -> mantul di sisi yang sama.
        # Waktu terbang 8 frame = 0,27 s (lolos penjaga waktu), jadi yang nolak memang penjaga net.
        hx, hy = self.HIT_TRACK[12]
        box = (hx - 20, hy - 30, hx + 20, hy + 50)
        res = self.run_hit_video([12], [box])
        bounce = self.bounce_near(res, 20)
        self.assertIsNone(bounce.speed_kmh)
        self.assertEqual(res.pipeline["speed"].get("rejected_nggak_nyebrang_net"), 1)

    def test_missing_hit_model_falls_back_to_old_method(self):
        def boom(track):
            raise FileNotFoundError("models/ctb_hit_split_train.cbm")

        with patch.object(settings, "VIDEO_SPEED_METHOD", "avg_hit_to_bounce"), \
                patch.object(vs_mod.VideoService, "_detect_hits", staticmethod(boom)), \
                self.use_detector(ScriptedDetector(self.HIT_TRACK)):
            res = self.service.process_video(self.make_video(31, size=(640, 360)),
                                             custom_corners=self.MANUAL_CORNERS)
        self.assertEqual(res.pipeline["speed_method"], "instant_pre_bounce")
        self.assertTrue(any("cara lama" in w for w in res.pipeline["warnings"]))

    def test_person_detector_error_mid_run_does_not_fail_job(self):
        class BrokenPersons:
            def detect(self, frame):
                raise RuntimeError("YOLO kehabisan memori")

        with patch.object(settings, "VIDEO_SPEED_METHOD", "avg_hit_to_bounce"), \
                patch.object(vs_mod.VideoService, "_detect_hits",
                             staticmethod(lambda tr: [(5, tr[5][0], tr[5][1])])), \
                patch.object(vs_mod.VideoService, "_make_person_detector", staticmethod(lambda: BrokenPersons())), \
                self.use_detector(ScriptedDetector(self.HIT_TRACK)):
            res = self.service.process_video(self.make_video(31, size=(640, 360)),
                                             custom_corners=self.MANUAL_CORNERS)
        self.assertEqual(res.pipeline["speed_method"], "instant_pre_bounce")
        self.assertTrue(any("YOLO kehabisan memori" in w for w in res.pipeline["warnings"]))
        self.assertTrue(all(b.is_in is not None for b in res.bounces))

    def test_pipeline_records_stage_timings(self):
        with self.use_detector(ScriptedDetector([(20.0, 30.0)] * 15)):
            res = self.service.process_video(self.make_video(15))
        p = res.pipeline
        expected = {"court_calibration", "model_load", "ball_detection", "video_decode_other",
                    "bounce_detection", "hit_speed", "postprocess"}
        self.assertEqual(set(p["timings_s"]), expected)
        self.assertAlmostEqual(sum(p["timings_s"].values()), p["processing_seconds"], delta=0.5)
        self.assertEqual(p["timestamp_resolution_s"], round(1.0 / res.fps, 4))
        self.assertIsNotNone(p["processing_to_video_ratio"])
        json.loads(res.model_dump_json())  # tetap bisa diserialisasi


if __name__ == "__main__":
    unittest.main()
