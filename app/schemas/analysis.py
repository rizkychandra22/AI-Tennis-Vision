from pydantic import BaseModel
from typing import Any, Dict, List, Optional


class Point2D(BaseModel):
    x: float
    y: float


class TrajectoryPoint(BaseModel):
    frame_idx: int
    timestamp: float
    pixel: Point2D
    court: Optional[Point2D] = None
    confidence: float = 1.0


class BounceEvent(BaseModel):
    frame_idx: int
    timestamp: float
    pixel_coord: Point2D
    # 3 field di bawah + speed_kmh = null kalau kalibrasi lapangan nggak valid (pipeline.court_reliable = false):
    # posisi di lapangan nggak diketahui, jadi IN/OUT juga nggak diketahui. null != OUT.
    court_coord: Optional[Point2D] = None
    speed_kmh: Optional[float] = None  # null = nggak bisa dihitung (bukan 0, bukan angka karangan)
    is_in: Optional[bool] = None
    distance_to_line_cm: Optional[float] = None
    # Frame pukulan yang dipakai buat speed rata-rata (pukulan -> mantul). null = speed nggak dari pukulan.
    hit_frame_idx: Optional[int] = None
    bounce_index: int


class ShotMetric(BaseModel):
    shot_number: int
    speed_kmh: float
    is_in: bool
    bounce: Optional[BounceEvent] = None


class AnalysisSummary(BaseModel):
    total_shots: Optional[int] = None  # null = belum dihitung (deteksi pukulan belum ada)
    total_bounces: int
    # null = IN/OUT nggak diketahui (kalibrasi lapangan nggak valid)
    in_count: Optional[int] = None
    out_count: Optional[int] = None
    in_percentage: Optional[float] = None
    max_speed_kmh: Optional[float] = None
    avg_speed_kmh: Optional[float] = None


class VideoAnalysisResponse(BaseModel):
    video_id: str
    filename: str
    fps: float
    total_frames: int
    duration_seconds: float
    bounces: List[BounceEvent]
    summary: AnalysisSummary
    trajectory_sample: List[TrajectoryPoint]
    # Info cara hasil ini dibuat (detector, metode bounce, kalibrasi, peringatan, waktu proses).
    pipeline: Optional[Dict[str, Any]] = None


class AnalysisJobStatus(BaseModel):
    """Status job analisis video di background. job_id == video_id hasil akhirnya."""
    job_id: str
    status: str                       # queued | processing | done | failed
    filename: Optional[str] = None    # nama file asli yang di-upload
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    frames_done: int = 0
    total_frames: Optional[int] = None
    progress: float = 0.0             # 0.0 - 1.0
    eta_seconds: Optional[float] = None
    queue_position: Optional[int] = None  # 1 = berikutnya diproses (cuma saat queued)
    error: Optional[str] = None
    result_url: Optional[str] = None


class AnalysisListItem(BaseModel):
    """Ringkasan 1 hasil analisis, buat halaman History."""
    video_id: str
    filename: str
    original_filename: Optional[str] = None
    created_at: Optional[str] = None
    duration_seconds: float
    total_bounces: int
    in_count: Optional[int] = None
    out_count: Optional[int] = None
    in_percentage: Optional[float] = None
    max_speed_kmh: Optional[float] = None
    detector: Optional[str] = None
    calibration: Optional[str] = None
    game_mode: Optional[str] = None
