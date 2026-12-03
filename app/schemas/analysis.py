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
    court_coord: Point2D
    speed_kmh: Optional[float] = None  # null = nggak bisa dihitung (bukan 0, bukan angka karangan)
    is_in: bool
    distance_to_line_cm: float
    bounce_index: int


class ShotMetric(BaseModel):
    shot_number: int
    speed_kmh: float
    is_in: bool
    bounce: Optional[BounceEvent] = None


class AnalysisSummary(BaseModel):
    total_shots: Optional[int] = None  # null = belum dihitung (deteksi pukulan belum ada)
    total_bounces: int
    in_count: int
    out_count: int
    in_percentage: float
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
