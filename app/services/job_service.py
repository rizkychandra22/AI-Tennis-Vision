"""Persistent background job registry for uploaded video analysis.

Job metadata is stored in SQLite so API workers can read the same status and a
process restart does not immediately turn every active job into a 404. For
production, JOB_STORE_PATH must point to a persistent volume shared by the API
processes that serve these requests.
"""
import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Iterator, List, Optional, Tuple

from app.core.config import settings
from app.schemas.analysis import AnalysisJobStatus
from app.services.analysis_service import analysis_service
from app.services.video_service import video_service

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class JobService:
    def __init__(self):
        self._db_path = os.path.abspath(settings.JOB_STORE_PATH)
        os.makedirs(os.path.dirname(self._db_path), exist_ok=True)
        self._lock = threading.Lock()
        self._submitted: set[str] = set()
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, settings.VIDEO_JOB_WORKERS),
            thread_name_prefix="video-job",
        )
        self._initialize_store()
        self._recover_processing_jobs()
        self._enqueue_pending_jobs()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self._db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize_store(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS analysis_jobs (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    filename TEXT,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    frames_done INTEGER NOT NULL DEFAULT 0,
                    total_frames INTEGER,
                    progress REAL NOT NULL DEFAULT 0,
                    eta_seconds REAL,
                    error TEXT,
                    result_url TEXT,
                    video_path TEXT NOT NULL,
                    calibration_corners TEXT,
                    game_mode TEXT,
                    worker_token TEXT,
                    heartbeat_ts REAL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_analysis_jobs_status_sequence "
                "ON analysis_jobs(status, sequence)"
            )

    def _fetch_row(self, job_id: str) -> Optional[sqlite3.Row]:
        with self._connect() as connection:
            return connection.execute(
                "SELECT * FROM analysis_jobs WHERE job_id = ?", (job_id,)
            ).fetchone()

    def _mark_result_done(self, job_id: str) -> bool:
        result = analysis_service.get_result(job_id)
        if result is None:
            return False

        finished_at = (result.pipeline or {}).get("created_at") or _now()
        with self._connect() as connection:
            connection.execute(
                """UPDATE analysis_jobs
                   SET status = 'done', finished_at = ?, frames_done = ?, total_frames = ?,
                       progress = 1, eta_seconds = 0, error = NULL,
                       result_url = ?, worker_token = NULL, heartbeat_ts = NULL
                   WHERE job_id = ?""",
                (
                    finished_at,
                    result.total_frames,
                    result.total_frames,
                    f"{settings.API_STR}/analysis/result/{result.video_id}",
                    job_id,
                ),
            )
        return True

    def _recover_processing_job(self, job_id: str) -> None:
        row = self._fetch_row(job_id)
        if row is None or row["status"] != "processing":
            return
        if self._mark_result_done(job_id):
            return

        heartbeat = row["heartbeat_ts"] or 0
        stale_after = max(30, settings.JOB_STALE_AFTER_SECONDS)
        if time.time() - heartbeat < stale_after:
            return

        video_path = row["video_path"]
        if not video_path or not os.path.isfile(video_path):
            with self._connect() as connection:
                connection.execute(
                    """UPDATE analysis_jobs
                       SET status = 'failed', finished_at = ?, eta_seconds = NULL,
                           error = ?, worker_token = NULL, heartbeat_ts = NULL
                       WHERE job_id = ? AND status = 'processing' AND heartbeat_ts <= ?""",
                    (
                        _now(),
                        "Backend restarted before the analysis completed and the uploaded video "
                        "is no longer available. Upload the video again.",
                        job_id,
                        time.time() - stale_after,
                    ),
                )
            return

        with self._connect() as connection:
            cursor = connection.execute(
                """UPDATE analysis_jobs
                   SET status = 'queued', started_at = NULL, finished_at = NULL,
                       frames_done = 0, total_frames = NULL, progress = 0,
                       eta_seconds = NULL, error = NULL, worker_token = NULL,
                       heartbeat_ts = NULL
                   WHERE job_id = ? AND status = 'processing' AND heartbeat_ts <= ?""",
                (job_id, time.time() - stale_after),
            )
            should_enqueue = cursor.rowcount == 1
        if should_enqueue:
            self._enqueue(job_id)

    def _recover_processing_jobs(self) -> None:
        with self._connect() as connection:
            job_ids = [
                row["job_id"]
                for row in connection.execute(
                    "SELECT job_id FROM analysis_jobs WHERE status = 'processing'"
                )
            ]
        for job_id in job_ids:
            self._recover_processing_job(job_id)

    def _enqueue_pending_jobs(self) -> None:
        with self._connect() as connection:
            job_ids = [
                row["job_id"]
                for row in connection.execute(
                    "SELECT job_id FROM analysis_jobs WHERE status = 'queued' ORDER BY sequence"
                )
            ]
        for job_id in job_ids:
            self._enqueue(job_id)

    def _enqueue(self, job_id: str) -> None:
        with self._lock:
            if job_id in self._submitted:
                return
            self._submitted.add(job_id)

        future = self._executor.submit(self._run, job_id)
        future.add_done_callback(lambda _: self._forget_submitted(job_id))

    def _forget_submitted(self, job_id: str) -> None:
        with self._lock:
            self._submitted.discard(job_id)

    def submit(
        self,
        video_path: str,
        original_filename: Optional[str],
        corners: Optional[List[Tuple[float, float]]],
        game_mode: Optional[str] = None,
    ) -> AnalysisJobStatus:
        job_id = os.path.splitext(os.path.basename(video_path))[0]
        created_at = _now()
        corners_json = json.dumps(corners) if corners is not None else None
        with self._connect() as connection:
            connection.execute(
                """INSERT INTO analysis_jobs (
                       job_id, status, filename, created_at, frames_done, progress,
                       video_path, calibration_corners, game_mode
                   ) VALUES (?, 'queued', ?, ?, 0, 0, ?, ?, ?)""",
                (job_id, original_filename, created_at, video_path, corners_json, game_mode),
            )
        self._enqueue(job_id)
        job = self.get(job_id)
        if job is None:
            raise RuntimeError(f"Job {job_id} tidak tersimpan setelah dibuat.")
        return job

    def _claim(self, job_id: str, worker_token: str) -> bool:
        now = _now()
        with self._connect() as connection:
            cursor = connection.execute(
                """UPDATE analysis_jobs
                   SET status = 'processing', started_at = ?, finished_at = NULL,
                       eta_seconds = NULL, error = NULL, worker_token = ?, heartbeat_ts = ?
                   WHERE job_id = ? AND status = 'queued'""",
                (now, worker_token, time.time(), job_id),
            )
            return cursor.rowcount == 1

    def _run(self, job_id: str) -> None:
        worker_token = str(uuid.uuid4())
        if not self._claim(job_id, worker_token):
            return

        row = self._fetch_row(job_id)
        if row is None:
            return
        video_path = row["video_path"]
        original_filename = row["filename"]
        corners_data = json.loads(row["calibration_corners"]) if row["calibration_corners"] else None
        corners = [tuple(point) for point in corners_data] if corners_data else None
        game_mode = row["game_mode"]
        started = time.monotonic()
        frame_started: Optional[float] = None

        def progress(done: int, total: int):
            nonlocal frame_started
            now = time.monotonic()
            total = total or None
            progress_value = round(min(done / total, 1.0), 4) if total else 0.0
            if done <= 0:
                frame_started = now
                eta = None
            else:
                base_time = frame_started if frame_started is not None else started
                elapsed = max(0.0, now - base_time)
                eta = round(elapsed / done * max(total - done, 0), 1) if total else None
            with self._connect() as connection:
                connection.execute(
                    """UPDATE analysis_jobs
                       SET frames_done = ?, total_frames = ?, progress = ?,
                           eta_seconds = ?, heartbeat_ts = ?
                       WHERE job_id = ? AND status = 'processing' AND worker_token = ?""",
                    (done, total, progress_value, eta, time.time(), job_id, worker_token),
                )

        try:
            result = video_service.process_video(
                video_path,
                custom_corners=corners,
                progress_cb=progress,
                original_filename=original_filename,
                game_mode=game_mode,
            )
            with self._connect() as connection:
                connection.execute(
                    """UPDATE analysis_jobs
                       SET status = 'done', finished_at = ?, progress = 1,
                           frames_done = ?, total_frames = ?, eta_seconds = 0,
                           error = NULL, result_url = ?, heartbeat_ts = NULL
                       WHERE job_id = ? AND status = 'processing' AND worker_token = ?""",
                    (
                        _now(),
                        result.total_frames,
                        result.total_frames,
                        f"{settings.API_STR}/analysis/result/{result.video_id}",
                        job_id,
                        worker_token,
                    ),
                )
        except Exception as error:
            logger.exception("Job %s gagal", job_id)
            with self._connect() as connection:
                connection.execute(
                    """UPDATE analysis_jobs
                       SET status = 'failed', finished_at = ?, eta_seconds = NULL,
                           error = ?, heartbeat_ts = NULL
                       WHERE job_id = ? AND status = 'processing' AND worker_token = ?""",
                    (_now(), f"{type(error).__name__}: {error}", job_id, worker_token),
                )
        finally:
            if not settings.KEEP_UPLOADS:
                row = self._fetch_row(job_id)
                owns_job = row is not None and row["worker_token"] == worker_token
                if owns_job:
                    try:
                        os.remove(video_path)
                    except OSError:
                        pass

    def _to_schema(self, row: sqlite3.Row) -> AnalysisJobStatus:
        queue_position = None
        if row["status"] == "queued":
            with self._connect() as connection:
                earlier = connection.execute(
                    """SELECT COUNT(*) AS count FROM analysis_jobs
                       WHERE status = 'queued' AND sequence < ?""",
                    (row["sequence"],),
                ).fetchone()
            queue_position = 1 + earlier["count"]

        return AnalysisJobStatus(
            job_id=row["job_id"],
            status=row["status"],
            filename=row["filename"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            frames_done=row["frames_done"],
            total_frames=row["total_frames"],
            progress=row["progress"],
            eta_seconds=row["eta_seconds"],
            queue_position=queue_position,
            error=row["error"],
            result_url=row["result_url"],
        )

    def get(self, job_id: str) -> Optional[AnalysisJobStatus]:
        row = self._fetch_row(job_id)
        if row is None:
            return None
        if row["status"] == "processing":
            self._recover_processing_job(job_id)
            row = self._fetch_row(job_id)
        return self._to_schema(row) if row is not None else None

    def list(self, limit: int = 50) -> List[AnalysisJobStatus]:
        self._recover_processing_jobs()
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM analysis_jobs ORDER BY sequence DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._to_schema(row) for row in rows]


job_service = JobService()
