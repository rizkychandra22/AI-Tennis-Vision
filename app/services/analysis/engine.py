"""Shared analysis engine for uploaded videos and live sessions.

Adapters provide ordered frames and timestamps. This engine owns the detector,
temporal bounce analysis, court projection, speed policy, and IN/OUT decision so
the two input paths do not carry separate implementations of those rules.
"""
import logging
import math
import os
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from app.core.config import settings
from app.schemas.analysis import BounceEvent, Point2D
from app.vision.ball_detector import BallDetector
from app.vision.bounce_detector import BounceDetector
from app.vision.court import CourtModel
from app.vision.hit_speed import (
    PersonDetector,
    ball_window,
    choose_hit,
    feet_point,
    hit_candidates,
    rank_by_score,
    speed_for_pair,
)
from app.vision.in_out_classifier import InOutClassifier

logger = logging.getLogger(__name__)

Pt = Tuple[float, float]
Track = List[Optional[Pt]]
FrameProvider = Callable[[int], Optional[np.ndarray]]
DetectorResult = Tuple[bool, Optional[Pt], Optional[float], Optional[BounceEvent]]


@dataclass
class AnalysisSnapshot:
    """Analysis output assembled from the detections collected by one engine."""

    bounces: List[BounceEvent]
    track: Track
    raw_trajectory: List[Tuple[int, float, float]]
    tracked: List[Tuple[int, float, float, float]]
    speed_method: Optional[str]
    speed_info: Dict[str, int]
    bounce_method: str
    bounce_info: Dict[str, float]
    timings_s: Dict[str, float]


def build_ball_detector(warnings: Optional[List[str]] = None):
    """Build the configured ball detector shared by upload and live adapters."""
    warnings = warnings if warnings is not None else []
    mode = (settings.VIDEO_DETECTOR or "tracknet").lower()
    if mode == "tracknet":
        from app.vision.tracknet_detector import TrackNetBallDetector

        backends = [settings.TRACKNET_BACKEND]
        if (settings.TRACKNET_BACKEND or "torch").lower() != "torch":
            backends.append("torch")
        for backend in backends:
            try:
                detector = TrackNetBallDetector(
                    settings.TRACKNET_WEIGHTS,
                    settings.TORCH_DEVICE,
                    backend=backend,
                    int8_path=settings.TRACKNET_INT8_MODEL,
                    ov_precision=settings.OPENVINO_PRECISION,
                )
                return detector, "tracknet", detector.device
            except Exception as error:
                message = f"TrackNet backend '{backend}' tidak bisa dipakai ({type(error).__name__}: {error})"
                warnings.append(message)
                logger.warning(message)
        warnings.append("Fallback ke YOLO COCO (akurasi rendah)")
    elif mode != "yolo":
        warnings.append(f"VIDEO_DETECTOR '{mode}' tidak dikenal; pakai YOLO")
    return BallDetector(), "yolo", None


def build_bounce_detector(warnings: Optional[List[str]] = None):
    """Build the configured bounce detector shared by upload and live adapters."""
    warnings = warnings if warnings is not None else []
    mode = (settings.VIDEO_BOUNCE or "catboost").lower()
    if mode == "catboost":
        from app.vision.bounce_catboost import CatBoostBounceDetector

        configured_path = os.path.normcase(os.path.normpath(settings.CATBOOST_BOUNCE_MODEL))
        fallback_path = os.path.normcase(os.path.normpath(settings.CATBOOST_BOUNCE_FALLBACK_MODEL))
        if configured_path == fallback_path:
            candidates = [(settings.CATBOOST_BOUNCE_MODEL, settings.CATBOOST_BOUNCE_FALLBACK_THRESHOLD,
                           "catboost_pretrained")]
        else:
            candidates = [
                (settings.CATBOOST_BOUNCE_MODEL, settings.CATBOOST_BOUNCE_THRESHOLD, "catboost_split_train"),
                (settings.CATBOOST_BOUNCE_FALLBACK_MODEL, settings.CATBOOST_BOUNCE_FALLBACK_THRESHOLD,
                 "catboost_pretrained"),
            ]
        for model_path, threshold, name in candidates:
            if not model_path:
                continue
            try:
                detector = CatBoostBounceDetector(model_path, threshold=threshold)
                if name == "catboost_pretrained":
                    message = (f"Model bounce train-only tidak tersedia; memakai model fallback {model_path} "
                               f"(threshold {threshold})")
                    warnings.append(message)
                    logger.warning(message)
                return detector, name
            except Exception as error:
                message = f"Model bounce {model_path} tidak bisa dipakai ({type(error).__name__}: {error})"
                warnings.append(message)
                logger.warning(message)
        warnings.append("Fallback ke BounceDetector repository; akurasinya lebih rendah dari CatBoost")
    elif mode != "repo":
        warnings.append(f"VIDEO_BOUNCE '{mode}' tidak dikenal; pakai BounceDetector repo")
    return BounceDetector(), "repo"


class AnalysisEngine:
    """Per-stream, per-video analysis state and shared feature calculations."""

    LIVE_BOUNCE_WINDOW = 20

    def __init__(
        self,
        fps: float = 30.0,
        court: Optional[CourtModel] = None,
        calibration_valid: bool = False,
        game_mode: Optional[str] = None,
        detector=None,
        detector_name: Optional[str] = None,
        device: Optional[str] = None,
        bounce_detector=None,
        bounce_method: Optional[str] = None,
        frame_provider: Optional[FrameProvider] = None,
        hit_detector: Optional[Callable[[Track], list]] = None,
        person_detector_factory: Optional[Callable[[], PersonDetector]] = None,
    ):
        self.fps = fps if fps > 0 else 30.0
        self.game_mode = self._resolve_game_mode(game_mode)
        self.court = court or CourtModel()
        self.calibration_valid = bool(calibration_valid and self.court.is_calibrated())
        self.classifier = InOutClassifier(self.court, doubles=self.game_mode == "doubles")
        self.warnings: List[str] = []

        if detector is None:
            detector, detector_name, device = build_ball_detector(self.warnings)
        self.detector = detector
        self.detector_name = detector_name or getattr(detector, "backend", "custom")
        self.device = device

        if bounce_detector is None:
            bounce_detector, bounce_method = build_bounce_detector(self.warnings)
        self.bounce_detector = bounce_detector
        self.bounce_method = bounce_method or "custom"
        self.frame_provider = frame_provider
        self.hit_detector = hit_detector
        self.person_detector_factory = person_detector_factory

        self.track: Track = []
        self.raw_trajectory: List[Tuple[int, float, float]] = []
        self.tracked: List[Tuple[int, float, float, float]] = []
        self.frame_ids: List[int] = []
        self.timestamps: List[float] = []
        self._live_candidate_frames: set[int] = set()
        self._live_candidate_streak: Dict[int, int] = {}
        self._emitted_live_bounces: set[int] = set()
        self._person_detector: Optional[PersonDetector] = None
        self._person_detection_cache: Dict[int, List[tuple]] = {}
        self._bounce_diagnostics: Dict[str, float] = {}

    @staticmethod
    def _resolve_game_mode(game_mode: Optional[str]) -> str:
        mode = (game_mode or settings.VIDEO_GAME_MODE or "singles").strip().lower()
        if mode not in ("singles", "doubles"):
            raise ValueError(f"game_mode harus salah satu dari singles, doubles, bukan {game_mode!r}")
        return mode

    def set_frame_provider(self, provider: Optional[FrameProvider]) -> None:
        self.frame_provider = provider

    def set_calibration(self, corners: List[Tuple[float, float]]) -> None:
        self.court.set_homography_from_corners(corners)
        self.calibration_valid = self.court.is_calibrated()
        self.classifier = InOutClassifier(self.court, doubles=self.game_mode == "doubles")

    def process_frame(self, frame: np.ndarray, frame_idx: int, timestamp: float) -> DetectorResult:
        """Consume one ordered frame and return only newly confirmed bounce events.

        CatBoost bounce scoring needs future samples. Live output is therefore
        delayed until the candidate is stable across successive temporal windows.
        Upload calls ``finalize`` after the final frame to flush all candidates.
        """
        detection = self.detector.detect(frame)
        ball_pixel = (float(detection[0]), float(detection[1])) if detection is not None else None
        confidence = float(detection[2]) if detection is not None and len(detection) > 2 else 1.0

        local_idx = len(self.track)
        self.frame_ids.append(frame_idx)
        self.timestamps.append(float(timestamp))
        self.track.append(ball_pixel)
        if ball_pixel is not None:
            self.raw_trajectory.append((local_idx, ball_pixel[0], ball_pixel[1]))
            self.tracked.append((frame_idx, ball_pixel[0], ball_pixel[1], confidence))

        bounce_event = self._next_live_bounce(local_idx)
        speed = bounce_event.speed_kmh if bounce_event is not None else None
        return ball_pixel is not None, ball_pixel, speed, bounce_event

    def _detect_bounces(self, track: Sequence[Optional[Pt]], raw: Sequence[Tuple[int, float, float]]):
        if hasattr(self.bounce_detector, "detect_with_diagnostics"):
            candidates, self._bounce_diagnostics = self.bounce_detector.detect_with_diagnostics(track)
            return candidates
        if hasattr(self.bounce_detector, "detect"):
            candidates = self.bounce_detector.detect(track)
        else:
            candidates = self.bounce_detector.detect_in_batch(list(raw))
        self._bounce_diagnostics = {
            "observed_points": float(sum(point is not None for point in track)),
            "features_evaluated": float(len(raw)),
            "candidate_count": float(len(candidates)),
            "max_score": -1.0,
            "threshold": -1.0,
        }
        return candidates

    def _detect_live_window(self, local_idx: int) -> List[Tuple[int, float, float]]:
        start = max(0, local_idx - self.LIVE_BOUNCE_WINDOW + 1)
        window_track = self.track[start : local_idx + 1]
        window_raw = [(idx - start, x, y) for idx, x, y in self.raw_trajectory if idx >= start]
        candidates = self._detect_bounces(window_track, window_raw)
        return [(start + int(frame), float(x), float(y)) for frame, x, y in candidates]

    def _next_live_bounce(self, local_idx: int) -> Optional[BounceEvent]:
        if len(self.track) < 5:
            return None
        candidates = self._detect_live_window(local_idx)
        current_frames = {frame for frame, _, _ in candidates if frame <= local_idx - 2}
        for frame in current_frames:
            self._live_candidate_streak[frame] = self._live_candidate_streak.get(frame, 0) + 1
        for frame in list(self._live_candidate_streak):
            if frame not in current_frames and frame not in self._live_candidate_frames:
                self._live_candidate_streak.pop(frame, None)
        self._live_candidate_frames = current_frames

        ready = sorted(
            frame
            for frame in current_frames
            if frame not in self._emitted_live_bounces and self._live_candidate_streak.get(frame, 0) >= 2
        )
        if not ready:
            return None

        frame = ready[0]
        candidate = next(item for item in candidates if item[0] == frame)
        snapshot = self._build_snapshot([candidate], live=True)
        event = snapshot.bounces[0] if snapshot.bounces else None
        self._emitted_live_bounces.add(frame)
        return event

    def finalize(self, frame_provider: Optional[FrameProvider] = None) -> AnalysisSnapshot:
        """Analyze the completed trajectory with the same feature rules as live."""
        if frame_provider is not None:
            self.frame_provider = frame_provider
        started = time.perf_counter()
        detected = self._detect_bounces(self.track, self.raw_trajectory)
        bounce_seconds = time.perf_counter() - started
        snapshot = self._build_snapshot(detected, live=False)
        snapshot.timings_s["bounce_detection"] = bounce_seconds
        snapshot.bounce_info = {
            **self._bounce_diagnostics,
            "frames_processed": float(len(self.track)),
            "max_missing_frames": float(self._max_missing_frames(self.track)),
        }
        if not detected:
            info = self._bounce_diagnostics
            if self.bounce_method.startswith("catboost") and info.get("features_evaluated", 0) <= 0:
                self.warnings.append("Bounce tidak dianalisis: lintasan tidak memiliki titik berurutan yang cukup")
            elif self.bounce_method.startswith("catboost"):
                self.warnings.append(
                    "Model bounce tidak menemukan kandidat di atas ambang "
                    f"(skor tertinggi {info.get('max_score', 0.0):.3f}, "
                    f"ambang {info.get('threshold', 0.0):.2f})"
                )
            else:
                self.warnings.append("Heuristik bounce tidak menemukan kandidat dari lintasan bola yang tersedia")
        return snapshot

    @staticmethod
    def _max_missing_frames(track: Sequence[Optional[Pt]]) -> int:
        longest = current = 0
        for point in track:
            if point is None:
                current += 1
                longest = max(longest, current)
            else:
                current = 0
        return longest

    def _build_snapshot(
        self,
        detected_bounces: Sequence[Tuple[int, float, float]],
        live: bool,
    ) -> AnalysisSnapshot:
        speed_method = (settings.VIDEO_SPEED_METHOD or "avg_hit_to_bounce").lower()
        speed_info: Dict[str, int] = {}
        hit_pairs: Dict[int, Tuple[int, Pt]] = {}
        timings: Dict[str, float] = {}
        stage_started = time.perf_counter()
        if not self.calibration_valid:
            speed_method = None
        elif speed_method == "avg_hit_to_bounce" and detected_bounces:
            try:
                hit_pairs, speed_info = self._hits_for_bounces(detected_bounces)
            except Exception as error:
                message = (
                    f"Speed rata-rata pukulan->mantul tidak bisa dipakai "
                    f"({type(error).__name__}: {error}); pakai cara lama (instant_pre_bounce)"
                )
                self.warnings.append(message)
                logger.warning(message)
                speed_method = "instant_pre_bounce"
        elif speed_method not in ("avg_hit_to_bounce", "instant_pre_bounce"):
            self.warnings.append(f"VIDEO_SPEED_METHOD '{speed_method}' tidak dikenal; pakai instant_pre_bounce")
            speed_method = "instant_pre_bounce"
        events: List[BounceEvent] = []
        for index, (local_idx, px, py) in enumerate(sorted(detected_bounces), start=1):
            frame_id = self.frame_ids[local_idx] if 0 <= local_idx < len(self.frame_ids) else local_idx
            timestamp = self.timestamps[local_idx] if 0 <= local_idx < len(self.timestamps) else local_idx / self.fps
            court_coord = None
            is_in = distance_cm = speed = hit_frame_idx = None
            if self.calibration_valid:
                cx, cy = self.court.pixel_to_court(px, py)
                is_in, distance_cm = self.classifier.classify((cx, cy))
                court_coord = Point2D(x=round(cx, 2), y=round(cy, 2))
                if speed_method == "avg_hit_to_bounce":
                    pair = hit_pairs.get(local_idx)
                    if pair is not None:
                        hit_local_idx, feet = pair
                        speed, reason = self._speed_for_hit_pair(feet, (px, py), hit_local_idx, local_idx)
                        if speed is not None:
                            hit_frame_idx = self.frame_ids[hit_local_idx]
                        else:
                            key = f"rejected_{reason}"
                            speed_info[key] = speed_info.get(key, 0) + 1
                elif speed_method == "instant_pre_bounce":
                    speed = self._instant_speed(local_idx, px, py)

            events.append(
                BounceEvent(
                    bounce_index=index,
                    frame_idx=frame_id,
                    timestamp=round(timestamp, 3),
                    pixel_coord=Point2D(x=round(px, 1), y=round(py, 1)),
                    court_coord=court_coord,
                    speed_kmh=speed,
                    is_in=is_in,
                    distance_to_line_cm=distance_cm,
                    hit_frame_idx=hit_frame_idx,
                )
            )

        return AnalysisSnapshot(
            bounces=events,
            track=list(self.track),
            raw_trajectory=list(self.raw_trajectory),
            tracked=list(self.tracked),
            speed_method=speed_method,
            speed_info=speed_info,
            bounce_method=self.bounce_method,
            bounce_info=dict(self._bounce_diagnostics),
            timings_s=timings | {"hit_speed": time.perf_counter() - stage_started},
        )

    def _ensure_person_detector(self) -> PersonDetector:
        if self._person_detector is None:
            self._person_detector = self.person_detector_factory() if self.person_detector_factory else PersonDetector(
                settings.MODELS_DIR, settings.YOLO_MODEL_NAME, settings.VIDEO_PERSON_CONF,
                settings.VIDEO_PERSON_IMGSZ)
        return self._person_detector

    def _hits_for_bounces(
        self,
        detected_bounces: Sequence[Tuple[int, float, float]],
    ) -> Tuple[Dict[int, Tuple[int, Pt]], Dict[str, int]]:
        info = {"hits_detected": 0, "hits_paired": 0, "hits_with_player": 0}
        if self.hit_detector is None:
            from app.vision.bounce_catboost import CatBoostBounceDetector
            detector = CatBoostBounceDetector(settings.VIDEO_HIT_MODEL, threshold=settings.VIDEO_HIT_THRESHOLD)
            hits = detector.detect_scored(self.track)
        else:
            hits = self.hit_detector(self.track)
        # (frame, x, y, skor); tanpa skor -> 0, urutan jadi yang paling baru dulu (perilaku lama)
        hit_scores = {int(hit[0]): float(hit[3]) if len(hit) > 3 else 0.0 for hit in hits}
        hit_frames = sorted(hit_scores)
        info["hits_detected"] = len(hit_frames)

        bounce_frames = [int(frame) for frame, _, _ in detected_bounces]
        candidates = self._hit_candidates_by_time(hit_frames, bounce_frames)
        info["hits_paired"] = sum(len(frames) for frames in candidates.values())
        if not candidates or self.frame_provider is None:
            return {}, info

        person_detector = self._ensure_person_detector()
        boxes_cache: Dict[int, list] = self._person_detection_cache

        def persons_at(local_frame: int) -> list:
            frame_id = self.frame_ids[local_frame]
            if local_frame not in boxes_cache:
                image = self.frame_provider(frame_id)
                boxes_cache[local_frame] = person_detector.detect(image) if image is not None else []
            return boxes_cache[local_frame]

        out: Dict[int, Tuple[int, Pt]] = {}
        for bounce_frame, hit_options in candidates.items():
            chosen = choose_hit(
                rank_by_score(hit_options, hit_scores),
                persons_at,
                lambda frame: ball_window(self.track, frame),
            )
            if chosen is not None:
                hit_frame, box = chosen
                out[bounce_frame] = (hit_frame, feet_point(box))
        info["hits_with_player"] = len(out)
        return out, info

    def _hit_candidates_by_time(
        self,
        hit_frames: Sequence[int],
        bounce_frames: Sequence[int],
    ) -> Dict[int, List[int]]:
        result: Dict[int, List[int]] = {}
        previous_bounce = -1
        for bounce_frame in sorted(bounce_frames):
            bounce_time = self.timestamps[bounce_frame]
            candidates = [
                hit_frame
                for hit_frame in hit_frames
                if previous_bounce < hit_frame < bounce_frame
                and settings.VIDEO_HIT_MIN_FLIGHT_S
                <= bounce_time - self.timestamps[hit_frame]
                <= settings.VIDEO_HIT_MAX_FLIGHT_S
            ]
            if candidates:
                result[bounce_frame] = sorted(candidates, reverse=True)
            previous_bounce = bounce_frame
        return result

    def _speed_for_hit_pair(self, start_px: Pt, bounce_px: Pt, hit_idx: int, bounce_idx: int):
        elapsed = self.timestamps[bounce_idx] - self.timestamps[hit_idx]
        frame_delta = bounce_idx - hit_idx
        effective_fps = frame_delta / elapsed if elapsed > 0 else 0.0
        return speed_for_pair(
            self.court.pixel_to_court,
            start_px,
            bounce_px,
            frame_delta,
            effective_fps,
            settings.VIDEO_SPEED_MIN_KMH,
            settings.VIDEO_SPEED_MAX_KMH,
        )

    def _instant_speed(self, bounce_idx: int, bounce_x: float, bounce_y: float) -> Optional[float]:
        for back in range(1, 4):
            previous_idx = bounce_idx - back
            if previous_idx < 0 or self.track[previous_idx] is None:
                continue
            elapsed = self.timestamps[bounce_idx] - self.timestamps[previous_idx]
            if elapsed <= 0:
                return None
            previous_x, previous_y = self.track[previous_idx]
            x1, y1 = self.court.pixel_to_court(previous_x, previous_y)
            x2, y2 = self.court.pixel_to_court(bounce_x, bounce_y)
            speed = math.hypot(x2 - x1, y2 - y1) / elapsed * 3.6
            if settings.VIDEO_SPEED_MIN_KMH <= speed <= settings.VIDEO_SPEED_MAX_KMH:
                return round(speed, 1)
            return None
        return None

    def recent_trajectory(self, limit: int = 20) -> List[Point2D]:
        return [Point2D(x=round(x, 1), y=round(y, 1)) for _, x, y, _ in self.tracked[-limit:]]

    def close(self) -> None:
        close = getattr(self.detector, "close", None)
        if callable(close):
            close()

