import asyncio
import json
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from typing import List
from pydantic import BaseModel
from app.schemas.live import LiveFrameTelemetry, CalibrationRequest, SessionInfo
from app.services.adapters.live.service import live_service
from app.services.adapters.live.session_manager import session_manager
from app.services.adapters.live.webrtc import webrtc_manager

router = APIRouter()
LIVE_SESSION_IDLE_TIMEOUT_SECONDS = 60


class WebRTCOfferPayload(BaseModel):
    sdp: str
    type: str


@router.post("/calibrate")
def calibrate_camera(payload: CalibrationRequest):
    """Calibrate camera homography with 4 corner points."""
    if len(payload.corners) != 4:
        return {"success": False, "error": "Exactly 4 corners are required."}

    session = session_manager.get_session(payload.session_id)
    if session is None or not session.is_active:
        raise HTTPException(status_code=404, detail="Live session not found")
    corners = [(c.x, c.y) for c in payload.corners]
    try:
        live_service.set_calibration(payload.session_id, corners)
    except KeyError:
        raise HTTPException(status_code=404, detail="Live session not found")
    with session.lock:
        session.calibrated = True
        session.corners = corners
    return {"success": True, "session_id": payload.session_id, "calibrated": True}


@router.get("/sessions", response_model=List[SessionInfo])
def get_active_sessions():
    """List active live streaming sessions."""
    return session_manager.list_active_sessions()


@router.post("/webrtc/offer")
async def handle_webrtc_offer(payload: WebRTCOfferPayload):
    """Handle WebRTC negotiation offer for real-time live video stream."""
    answer = await webrtc_manager.handle_offer(sdp=payload.sdp, type_=payload.type)
    return answer


@router.websocket("/ws")
async def websocket_live_stream(websocket: WebSocket):
    """Real-time WebSocket endpoint for smartphone camera or live video streaming.
    Receives JPEG binary bytes or JSON control frames, and streams back LiveFrameTelemetry.
    """
    await websocket.accept()
    session = session_manager.create_session()
    try:
        live_service.create_session(session.session_id)
        await websocket.send_json({"event": "session_started", "session_id": session.session_id})
        while True:
            data = await asyncio.wait_for(
                websocket.receive(), timeout=LIVE_SESSION_IDLE_TIMEOUT_SECONDS
            )

            if "bytes" in data and data["bytes"]:
                telemetry = live_service.process_frame_bytes(session.session_id, data["bytes"])
                with session.lock:
                    session.total_frames += 1
                    if telemetry.bounce_detected:
                        session.total_bounces += 1
                await websocket.send_text(telemetry.model_dump_json())
            elif "text" in data and data["text"]:
                msg = data["text"]
                if msg == "ping":
                    await websocket.send_text("pong")
                else:
                    try:
                        parsed = json.loads(msg)
                        if parsed.get("action") == "calibrate" and "corners" in parsed:
                            pts = [(float(p["x"]), float(p["y"])) for p in parsed["corners"]]
                            live_service.set_calibration(session.session_id, pts)
                            with session.lock:
                                session.calibrated = True
                                session.corners = pts
                            await websocket.send_text(json.dumps({"session_id": session.session_id, "calibrated": True}))
                    except Exception:
                        pass
    except WebSocketDisconnect:
        pass
    except asyncio.TimeoutError:
        await websocket.close(code=1001, reason="Live session idle timeout")
    finally:
        live_service.close_session(session.session_id)
        session_manager.close_session(session.session_id)
