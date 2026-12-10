import time
import uuid
from typing import Dict, Optional, List, Tuple
from threading import RLock
from app.schemas.live import SessionInfo


class LiveSession:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.created_at = time.time()
        self.is_active = True
        self.calibrated = False
        self.corners: Optional[List[Tuple[float, float]]] = None
        self.total_frames = 0
        self.total_bounces = 0
        self.lock = RLock()

    def to_info(self) -> SessionInfo:
        with self.lock:
            return SessionInfo(
                session_id=self.session_id,
                created_at=self.created_at,
                is_active=self.is_active,
                calibrated=self.calibrated,
                total_frames_processed=self.total_frames,
                total_bounces_detected=self.total_bounces
            )


class SessionManager:
    """Manages active live streaming sessions across WebSockets and WebRTC connections."""

    def __init__(self):
        self.sessions: Dict[str, LiveSession] = {}
        self._lock = RLock()

    def create_session(self, session_id: Optional[str] = None) -> LiveSession:
        sid = session_id or str(uuid.uuid4())
        with self._lock:
            if sid in self.sessions:
                raise ValueError("Session ID already exists")
            session = LiveSession(sid)
            self.sessions[sid] = session
            return session

    def get_session(self, session_id: str) -> Optional[LiveSession]:
        with self._lock:
            return self.sessions.get(session_id)

    def close_session(self, session_id: str):
        with self._lock:
            session = self.sessions.pop(session_id, None)
        if session is not None:
            with session.lock:
                session.is_active = False

    def close_all(self):
        with self._lock:
            session_ids = list(self.sessions)
        for session_id in session_ids:
            self.close_session(session_id)

    def list_active_sessions(self) -> List[SessionInfo]:
        with self._lock:
            sessions = list(self.sessions.values())
        return [s.to_info() for s in sessions if s.is_active]


session_manager = SessionManager()
