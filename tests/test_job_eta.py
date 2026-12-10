import os
import tempfile
import time
import unittest
from unittest.mock import patch

from app.schemas.analysis import AnalysisSummary, VideoAnalysisResponse
from app.services import job_service as js_mod


class JobEtaTests(unittest.TestCase):
    def test_eta_excludes_initial_calibration_and_model_load_overhead(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "jobs.sqlite3")
            results_dir = os.path.join(tmpdir, "results")
            video_path = os.path.join(tmpdir, "sample.mp4")
            with open(video_path, "wb") as f:
                f.write(b"fake")

            captured_etas = []

            def fake_process_video(path, custom_corners=None, progress_cb=None,
                                   original_filename=None, game_mode=None):
                # Simulate slow initial court calibration / model load (0.4s)
                time.sleep(0.4)
                # Frame loop starts -> emits done=0
                progress_cb(0, 60)
                # Fast per-frame loop: 5 frames in ~0.05s (~0.01s/frame)
                time.sleep(0.05)
                progress_cb(5, 60)
                status = jobs.get(job.job_id)
                captured_etas.append(status.eta_seconds)
                return VideoAnalysisResponse(
                    video_id=job.job_id,
                    filename=os.path.basename(path),
                    fps=30.0,
                    total_frames=60,
                    duration_seconds=2.0,
                    bounces=[],
                    summary=AnalysisSummary(
                        total_shots=None, total_bounces=0, in_count=None, out_count=None,
                        in_percentage=None, max_speed_kmh=None, avg_speed_kmh=None,
                    ),
                    trajectory_sample=[],
                    pipeline={"original_filename": original_filename},
                )

            with patch.object(js_mod.settings, "JOB_STORE_PATH", db_path), \
                 patch.object(js_mod.settings, "RESULTS_DIR", results_dir), \
                 patch.object(js_mod.settings, "KEEP_UPLOADS", True), \
                 patch.object(js_mod.analysis_service, "results_dir", results_dir, create=True), \
                 patch.object(js_mod.video_service, "process_video", side_effect=fake_process_video):
                jobs = js_mod.JobService()
                job = jobs.submit(video_path, "sample.mp4", None, "singles")
                deadline = time.time() + 5.0
                while time.time() < deadline:
                    cur = jobs.get(job.job_id)
                    if cur and cur.status in ("done", "failed"):
                        break
                    time.sleep(0.02)

            self.assertEqual(cur.status, "done")
            self.assertEqual(len(captured_etas), 1)
            # Without fix: (0.45 / 5) * 55 = ~4.95s; with fix: (0.05 / 5) * 55 = ~0.55s (well under 2.0s)
            self.assertIsNotNone(captured_etas[0])
            self.assertLess(captured_etas[0], 2.0)


if __name__ == "__main__":
    unittest.main()
