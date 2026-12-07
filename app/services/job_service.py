"""Antrian job analisis video (mode upload) yang jalan di background thread.

- Upload langsung dapat job_id (== video_id hasil akhirnya), server nggak nunggu proses selesai.
- Status, progres, dan perkiraan sisa waktu bisa dicek lewat GET /analysis/jobs/{job_id}.
- Status job disimpan di memori: kalau server restart, job yang belum selesai hilang
  (hasil yang sudah selesai tetap aman di data/results/).
"""
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from app.core.config import settings
from app.schemas.analysis import AnalysisJobStatus
from app.services.video_service import video_service

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class JobService:
    def __init__(self):
        self._jobs: Dict[str, dict] = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=max(1, settings.VIDEO_JOB_WORKERS),
                                            thread_name_prefix="video-job")

    # ------------------------------------------------------------------ #
    def submit(self, video_path: str, original_filename: Optional[str],
               corners: Optional[List[Tuple[float, float]]],
               game_mode: Optional[str] = None) -> AnalysisJobStatus:
        job_id = os.path.splitext(os.path.basename(video_path))[0]  # nama file upload = <uuid>
        job = {
            "job_id": job_id, "status": "queued", "filename": original_filename,
            "created_at": _now(), "started_at": None, "finished_at": None,
            "frames_done": 0, "total_frames": None, "progress": 0.0, "eta_seconds": None,
            "error": None, "result_url": None, "_t0": None, "_seq": time.monotonic(),
        }
        with self._lock:
            self._jobs[job_id] = job
        self._executor.submit(self._run, job_id, video_path, original_filename, corners, game_mode)
        return self.get(job_id)

    def _update(self, job_id: str, **kw):
        with self._lock:
            if job_id in self._jobs:
                self._jobs[job_id].update(kw)

    def _run(self, job_id: str, video_path: str, original_filename: Optional[str],
             corners: Optional[List[Tuple[float, float]]], game_mode: Optional[str] = None):
        self._update(job_id, status="processing", started_at=_now(), _t0=time.monotonic())

        def progress(done: int, total: int):
            with self._lock:
                job = self._jobs.get(job_id)
                if not job:
                    return
                job["frames_done"], job["total_frames"] = done, total or None
                if total:
                    job["progress"] = round(min(done / total, 1.0), 4)
                    elapsed = time.monotonic() - job["_t0"]
                    if done > 0:
                        job["eta_seconds"] = round(elapsed / done * max(total - done, 0), 1)

        try:
            res = video_service.process_video(video_path, custom_corners=corners, progress_cb=progress,
                                              original_filename=original_filename, game_mode=game_mode)
            self._update(job_id, status="done", finished_at=_now(), progress=1.0, eta_seconds=0.0,
                         result_url=f"{settings.API_STR}/analysis/result/{res.video_id}")
        except Exception as e:  # jangan ditelan diam-diam: simpan pesan error di job
            logger.exception("Job %s gagal", job_id)
            self._update(job_id, status="failed", finished_at=_now(), eta_seconds=None,
                         error=f"{type(e).__name__}: {e}")
        finally:
            if not settings.KEEP_UPLOADS:
                try:
                    os.remove(video_path)
                except OSError:
                    pass

    # ------------------------------------------------------------------ #
    def _to_schema(self, job: dict) -> AnalysisJobStatus:
        data = {k: v for k, v in job.items() if not k.startswith("_")}
        if job["status"] == "queued":
            with self._lock:
                data["queue_position"] = 1 + sum(
                    1 for j in self._jobs.values() if j["status"] == "queued" and j["_seq"] < job["_seq"])
        return AnalysisJobStatus(**data)

    def get(self, job_id: str) -> Optional[AnalysisJobStatus]:
        with self._lock:
            job = dict(self._jobs[job_id]) if job_id in self._jobs else None
        return self._to_schema(job) if job else None

    def list(self, limit: int = 50) -> List[AnalysisJobStatus]:
        with self._lock:
            jobs = sorted((dict(j) for j in self._jobs.values()), key=lambda j: j["_seq"], reverse=True)
        return [self._to_schema(j) for j in jobs[:limit]]


job_service = JobService()
