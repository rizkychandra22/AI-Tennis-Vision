"""Live frame adapter backed by the shared analysis engine."""

import time
from collections import OrderedDict, deque
from threading import RLock
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.schemas.analysis import Point2D
from app.schemas.live import LiveFrameTelemetry
from app.services.analysis.engine import AnalysisEngine


class LiveStreamState:
    def __init__(self, pipeline):
        self.pipeline = pipeline
        self.frame_counter = 0
        self.started_at = time.monotonic()
        self.recent_trajectory = deque(maxlen=20)
        self.frames = OrderedDict()
        self.lock = RLock()
        self.active = True


class LiveService:
    """Own per-session transport state; analytics are delegated to AnalysisEngine."""

    def __init__(self, pipeline_factory: Callable = AnalysisEngine):
        self._pipeline_factory = pipeline_factory
        self._states: Dict[str, LiveStreamState] = {}
        self._creating = set()
        self._lock = RLock()

    def create_session(self, session_id: str) -> None:
        with self._lock:
            if session_id in self._states or session_id in self._creating:
                raise ValueError("Live session already exists")
            self._creating.add(session_id)
        try:
            state = LiveStreamState(self._pipeline_factory())
        except Exception:
            with self._lock:
                self._creating.discard(session_id)
            raise
        with self._lock:
            if session_id not in self._creating:
                close = getattr(state.pipeline, "close", None)
                if callable(close):
                    close()
                raise ValueError("Live session was closed during initialization")
            self._creating.remove(session_id)
            self._states[session_id] = state

    def close_session(self, session_id: str) -> None:
        with self._lock:
            self._creating.discard(session_id)
            state = self._states.pop(session_id, None)
        if state is None:
            return
        with state.lock:
            state.active = False
            close = getattr(state.pipeline, "close", None)
            if callable(close):
                close()

    def close_all(self) -> None:
        with self._lock:
            ids = list(self._states)
        for session_id in ids:
            self.close_session(session_id)

    def _get_state(self, session_id: str) -> LiveStreamState:
        with self._lock:
            state = self._states.get(session_id)
        if state is None:
            raise KeyError("Unknown or closed live session")
        return state

    def set_calibration(self, session_id: str, corners: List[Tuple[float, float]]) -> None:
        state = self._get_state(session_id)
        with state.lock:
            if not state.active:
                raise KeyError("Unknown or closed live session")
            state.pipeline.set_calibration(corners)

    def process_frame_bytes(self, session_id: str, image_bytes: bytes) -> LiveFrameTelemetry:
        frame = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
        return self.process_frame(session_id, frame)

    def process_frame(self, session_id: str, frame: Optional[np.ndarray]) -> LiveFrameTelemetry:
        state = self._get_state(session_id)
        with state.lock:
            if not state.active:
                raise KeyError("Unknown or closed live session")
            state.frame_counter += 1
            frame_idx = state.frame_counter
            timestamp = time.monotonic() - state.started_at
            ball_detected, ball_pixel, speed, bounce_event = False, None, None, None
            if frame is not None:
                if isinstance(state.pipeline, AnalysisEngine):
                    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                    if ok:
                        state.frames[frame_idx] = encoded.tobytes()
                        while len(state.frames) > 240:
                            state.frames.popitem(last=False)

                        def frame_provider(index):
                            jpeg = state.frames.get(index)
                            if jpeg is None:
                                return None
                            return cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)

                        state.pipeline.set_frame_provider(frame_provider)
                    ball_detected, ball_pixel, speed, bounce_event = state.pipeline.process_frame(
                        frame=frame, frame_idx=frame_idx, timestamp=timestamp
                    )
                else:
                    # Preserve the injected pipeline interface used by embedders.
                    ball_detected, ball_pixel, speed, bounce_event = state.pipeline.process_frame(
                        frame=frame, frame_idx=frame_idx, timestamp=timestamp
                    )
            if ball_pixel is not None:
                state.recent_trajectory.append(Point2D(x=round(ball_pixel[0], 1), y=round(ball_pixel[1], 1)))
            return LiveFrameTelemetry(session_id=session_id, frame_idx=frame_idx,
                timestamp=round(timestamp, 3), ball_detected=ball_detected,
                current_speed_kmh=speed, bounce_detected=bounce_event is not None,
                last_bounce=bounce_event, recent_trajectory=list(state.recent_trajectory))


live_service = LiveService()
