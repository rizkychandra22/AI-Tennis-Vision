"""Video upload adapter for the shared tennis analysis engine."""

import logging
import os
import threading
import time
import uuid
from datetime import datetime
from typing import Callable, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from app.core.config import settings
from app.schemas.analysis import AnalysisSummary, Point2D, TrajectoryPoint, VideoAnalysisResponse
from app.services.analysis.engine import AnalysisEngine, build_ball_detector, build_bounce_detector
from app.services.analysis_service import analysis_service
from app.vision.court import CourtModel

logger = logging.getLogger(__name__)
ProgressFn = Callable[[int, int], None]
GAME_MODES = ("singles", "doubles")


def resolve_game_mode(game_mode: Optional[str]) -> str:
    mode = (game_mode or settings.VIDEO_GAME_MODE or "singles").strip().lower()
    if mode not in GAME_MODES:
        raise ValueError(f"game_mode harus salah satu dari {', '.join(GAME_MODES)}, bukan {game_mode!r}")
    return mode


class VideoService:
    """Decode uploaded frames and pass every frame through ``AnalysisEngine``."""

    def __init__(self):
        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
        os.makedirs(settings.RESULTS_DIR, exist_ok=True)
        self._lock = threading.Lock()

    # Kept as adapter factory methods for integrations which inject test/custom models.
    def _make_detector(self, warnings: List[str]):
        return build_ball_detector(warnings)

    def _make_bounce(self, warnings: List[str]):
        return build_bounce_detector(warnings)

    @staticmethod
    def _detect_hits(track):
        from app.vision.bounce_catboost import CatBoostBounceDetector
        return CatBoostBounceDetector(settings.VIDEO_HIT_MODEL,
                                      threshold=settings.VIDEO_HIT_THRESHOLD).detect(track)

    @staticmethod
    def _make_person_detector():
        from app.vision.hit_speed import PersonDetector
        return PersonDetector(settings.MODELS_DIR, settings.YOLO_MODEL_NAME,
                              settings.VIDEO_PERSON_CONF, settings.VIDEO_PERSON_IMGSZ)

    @staticmethod
    def _auto_calibrate(video_path: str, court: CourtModel, warnings: List[str]):
        if not settings.VIDEO_COURT_AUTO:
            return None, None
        try:
            from app.vision.court_detector import CourtDetector, auto_calibrate
            detector = CourtDetector(settings.COURT_WEIGHTS, settings.TORCH_DEVICE,
                                     refine=settings.VIDEO_COURT_REFINE)
            info = auto_calibrate(video_path, detector, settings.VIDEO_COURT_SAMPLES)
        except Exception as error:
            warnings.append(f"Deteksi lapangan otomatis tidak bisa dipakai ({type(error).__name__}: {error})")
            logger.warning(warnings[-1])
            return None, None
        min_ok = max(2, (info["frames_tried"] + 1) // 2)
        if info["corners"] is None or info["frames_ok"] < min_ok:
            warnings.append(f"Lapangan cuma kedeteksi di {info['frames_ok']}/{info['frames_tried']} frame sampel")
            return None, info
        if info["jitter_px"] is not None and info["jitter_px"] > settings.VIDEO_COURT_MAX_JITTER_PX:
            warnings.append("Posisi lapangan antar frame berubah; kalibrasi otomatis dianggap tidak valid")
            return None, info
        court.set_homography_from_corners(info["corners"])
        return "auto_court_detector", info

    @staticmethod
    def _sample_evenly(items: Sequence, max_n: int) -> list:
        if len(items) <= max_n:
            return list(items)
        indexes = np.unique(np.linspace(0, len(items) - 1, num=max_n).round().astype(int))
        return [items[i] for i in indexes]

    @staticmethod
    def _video_id_from_path(video_path: str) -> str:
        stem = os.path.splitext(os.path.basename(video_path))[0]
        try:
            return str(uuid.UUID(stem))
        except ValueError:
            return str(uuid.uuid4())

    def process_video(self, video_path: str,
                      custom_corners: Optional[List[Tuple[float, float]]] = None,
                      progress_cb: Optional[ProgressFn] = None,
                      original_filename: Optional[str] = None,
                      game_mode: Optional[str] = None) -> VideoAnalysisResponse:
        mode = resolve_game_mode(game_mode)
        with self._lock:
            return self._process_video(video_path, custom_corners, progress_cb, original_filename, mode)

    def _process_video(self, video_path, custom_corners, progress_cb, original_filename, game_mode):
        started = time.perf_counter()
        warnings: List[str] = []
        cap = cv2.VideoCapture(video_path)
        try:
            cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
            if not cap.isOpened():
                raise ValueError(f"Unable to open video source: {video_path}")

            fps = cap.get(cv2.CAP_PROP_FPS)
            if fps <= 0 or np.isnan(fps):
                fps = 30.0
                warnings.append("FPS video tidak terbaca; diasumsikan 30")
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            duration = total_frames / fps if fps else 0.0

            timings = {}
            stage = time.perf_counter()
            court = CourtModel()
            court_info = None
            if custom_corners and len(custom_corners) == 4:
                court.set_homography_from_corners(custom_corners)
                calibration = "manual_corners"
                court_info = {"corners": [list(map(float, point)) for point in custom_corners]}
            elif settings.VIDEO_COURT_AUTO and (height > width) and not settings.VIDEO_COURT_PORTRAIT_AUTO:
                calibration = None
                court_info = {
                    "frames_tried": 0,
                    "frames_ok": 0,
                    "corners": None,
                    "jitter_px": None,
                    "reproj_err_px": None,
                    "skipped": "portrait_video_auto_calibration_disabled",
                }
                warnings.append(
                    "Auto-kalibrasi court dilewati untuk video portrait; model court dilatih dengan frame landscape. "
                    "Gunakan video landscape atau aktifkan VIDEO_COURT_PORTRAIT_AUTO untuk mencoba deteksi."
                )
            else:
                calibration, court_info = self._auto_calibrate(video_path, court, warnings)
            if calibration is None:
                calibration = "default_perspective"
            court_reliable = calibration is not None and court.is_calibrated()
            if not court_reliable:
                warnings.append("Kalibrasi lapangan tidak valid: koordinat lapangan, IN/OUT, dan kecepatan tidak diketahui")
            timings["court_calibration"] = time.perf_counter() - stage

            stage = time.perf_counter()
            detector, detector_name, device = self._make_detector(warnings)
            bounce_detector, bounce_method = self._make_bounce(warnings)
            timings["model_load"] = time.perf_counter() - stage
            engine = AnalysisEngine(fps=fps, court=court, calibration_valid=court_reliable,
                                    game_mode=game_mode, detector=detector, detector_name=detector_name,
                                    device=device, bounce_detector=bounce_detector, bounce_method=bounce_method,
                                    hit_detector=self._detect_hits,
                                    person_detector_factory=self._make_person_detector)
            track = []
            tracked = []
            frame_idx = 0
            stage = time.perf_counter()
            detect_seconds = 0.0
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                t0 = time.perf_counter()
                engine.process_frame(frame, frame_idx, frame_idx / fps)
                detect_seconds += time.perf_counter() - t0
                frame_idx += 1
                if progress_cb and frame_idx % 5 == 0:
                    progress_cb(frame_idx, total_frames)
            timings["ball_detection"] = detect_seconds
            timings["video_decode_other"] = max(0.0, time.perf_counter() - stage - detect_seconds)
            if progress_cb:
                progress_cb(frame_idx, max(frame_idx, total_frames))

            def frame_provider(frame_number):
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
                ok, image = cap.read()
                return image if ok else None

            snapshot = engine.finalize(frame_provider=frame_provider)
            timings.update(snapshot.timings_s)
            warnings.extend(engine.warnings)
            track, tracked = snapshot.track, snapshot.tracked
            bounces = snapshot.bounces

            stage = time.perf_counter()
            total_bounces = len(bounces)
            in_count = out_count = in_pct = None
            if court_reliable:
                in_count = sum(b.is_in is True for b in bounces)
                out_count = sum(b.is_in is False for b in bounces)
                in_pct = round(in_count / total_bounces * 100, 1) if total_bounces else 0.0
            speeds = [b.speed_kmh for b in bounces if b.speed_kmh is not None]
            if not court_reliable:
                speed_unavailable_reason = "court_calibration_unavailable"
                in_out_unavailable_reason = "court_calibration_unavailable"
            else:
                in_out_unavailable_reason = None
                speed_unavailable_reason = (None if speeds else
                    "no_bounce_detected" if not bounces else "no_confident_hit_bounce_pair")
            summary = AnalysisSummary(total_shots=None, total_bounces=total_bounces, in_count=in_count,
                                      out_count=out_count, in_percentage=in_pct,
                                      max_speed_kmh=round(max(speeds), 1) if speeds else None,
                                      avg_speed_kmh=round(float(np.mean(speeds)), 1) if speeds else None)
            trajectory_points = []
            for f_idx, bx, by, confidence in self._sample_evenly(tracked, settings.VIDEO_TRAJECTORY_SAMPLE_MAX):
                court_point = None
                if court_reliable:
                    cx, cy = court.pixel_to_court(bx, by)
                    court_point = Point2D(x=round(cx, 2), y=round(cy, 2))
                trajectory_points.append(TrajectoryPoint(frame_idx=f_idx, timestamp=round(f_idx / fps, 3),
                    pixel=Point2D(x=round(bx, 1), y=round(by, 1)), court=court_point,
                    confidence=round(confidence, 2)))
            timings["postprocess"] = time.perf_counter() - stage

            elapsed = time.perf_counter() - started
            pipeline = {
                "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "original_filename": original_filename,
                "detector": detector_name,
                "tracknet_backend": getattr(detector, "backend", None),
                "bounce_method": snapshot.bounce_method,
                "calibration": calibration,
                "game_mode": game_mode,
                "court_reliable": court_reliable,
                "court": court_info,
                "speed_method": snapshot.speed_method,
                "speed": {**snapshot.speed_info, "bounces_with_speed": len(speeds)},
                "speed_unavailable_reason": speed_unavailable_reason,
                "in_out_unavailable_reason": in_out_unavailable_reason,
                "bounce_diagnostics": snapshot.bounce_info,
                "device": device,
                "frames_processed": frame_idx,
                "frames_with_ball": len(snapshot.tracked),
                "gap_fill": "none (trajectory = deteksi asli, frame tanpa deteksi dikosongkan)",
                "processing_seconds": round(elapsed, 1),
                "processing_fps": round(frame_idx / elapsed, 2) if elapsed else None,
                "processing_to_video_ratio": round(elapsed / duration, 1) if duration else None,
                "timings_s": {key: round(value, 2) for key, value in timings.items()},
                "timestamp_resolution_s": round(1.0 / fps, 4),
                "warnings": warnings,
            }
            response = VideoAnalysisResponse(video_id=self._video_id_from_path(video_path),
                filename=os.path.basename(video_path), fps=round(fps, 2), total_frames=total_frames,
                duration_seconds=round(duration, 2), bounces=bounces, summary=summary,
                trajectory_sample=trajectory_points, pipeline=pipeline)
            analysis_service.save_result(response)
            return response
        finally:
            cap.release()


video_service = VideoService()
