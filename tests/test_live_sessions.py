"""Focused checks for live session isolation and lifecycle."""

import unittest
import asyncio
import json
from unittest.mock import patch

import cv2
import numpy as np
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.api.live import websocket_live_stream
from app.services.live_service import LiveService, live_service
from app.services.adapters.live.session_manager import SessionManager, session_manager


class FakePipeline:
    def __init__(self):
        self.corners = None
        self.frames = []
        self.closed = False

    def set_calibration(self, corners):
        self.corners = list(corners)

    def process_frame(self, frame, frame_idx, timestamp):
        self.frames.append((frame_idx, timestamp))
        return True, (float(frame[0, 0, 0]), float(frame[0, 0, 1])), 0.0, None

    def close(self):
        self.closed = True


class FakeWebSocket:
    def __init__(self, messages, timeout=False):
        self.messages = iter(messages)
        self.timeout = timeout
        self.sent = []
        self.closed_with = None

    async def accept(self):
        pass

    async def send_json(self, payload):
        self.sent.append(payload)

    async def send_text(self, payload):
        self.sent.append(payload)

    async def receive(self):
        if self.timeout:
            raise asyncio.TimeoutError()
        try:
            return next(self.messages)
        except StopIteration:
            raise WebSocketDisconnect()

    async def close(self, code, reason):
        self.closed_with = (code, reason)


class LiveSessionIsolationTests(unittest.TestCase):
    def setUp(self):
        self.pipelines = []

        def factory():
            pipeline = FakePipeline()
            self.pipelines.append(pipeline)
            return pipeline

        self.service = LiveService(factory)

    def test_pipeline_calibration_counter_and_trajectory_are_per_session(self):
        self.service.create_session("camera-a")
        self.service.create_session("camera-b")
        self.service.set_calibration("camera-a", [(1, 2), (3, 4), (5, 6), (7, 8)])

        first_a = self.service.process_frame("camera-a", np.array([[[10, 11, 0]]], dtype=np.uint8))
        first_b = self.service.process_frame("camera-b", np.array([[[20, 21, 0]]], dtype=np.uint8))
        second_a = self.service.process_frame("camera-a", np.array([[[12, 13, 0]]], dtype=np.uint8))

        self.assertEqual(first_a.session_id, "camera-a")
        self.assertEqual(first_a.frame_idx, 1)
        self.assertEqual(first_b.session_id, "camera-b")
        self.assertEqual(first_b.frame_idx, 1)
        self.assertEqual(second_a.frame_idx, 2)
        self.assertEqual([p.corners for p in self.pipelines], [[(1, 2), (3, 4), (5, 6), (7, 8)], None])
        self.assertEqual([p.x for p in first_a.recent_trajectory], [10])
        self.assertEqual([p.x for p in first_b.recent_trajectory], [20])
        self.assertEqual([p.x for p in second_a.recent_trajectory], [10, 12])

    def test_close_reconnect_starts_clean_and_closes_old_pipeline(self):
        self.service.create_session("camera-a")
        old_pipeline = self.pipelines[0]
        self.service.set_calibration("camera-a", [(1, 2), (3, 4), (5, 6), (7, 8)])
        self.service.process_frame("camera-a", np.array([[[10, 11, 0]]], dtype=np.uint8))
        self.service.close_session("camera-a")

        self.assertTrue(old_pipeline.closed)
        with self.assertRaises(KeyError):
            self.service.process_frame("camera-a", None)

        self.service.create_session("camera-a")
        new_pipeline = self.pipelines[1]
        telemetry = self.service.process_frame("camera-a", np.array([[[30, 31, 0]]], dtype=np.uint8))
        self.assertIsNone(new_pipeline.corners)
        self.assertEqual(telemetry.frame_idx, 1)
        self.assertEqual([p.x for p in telemetry.recent_trajectory], [30])

    def test_failed_pipeline_initialization_does_not_register_state(self):
        service = LiveService(lambda: (_ for _ in ()).throw(RuntimeError("model load failed")))
        with self.assertRaisesRegex(RuntimeError, "model load failed"):
            service.create_session("failed")
        with self.assertRaises(KeyError):
            service.process_frame("failed", None)

    def test_session_manager_rejects_duplicate_ids_and_removes_closed_session(self):
        manager = SessionManager()
        manager.create_session("camera-a")
        with self.assertRaises(ValueError):
            manager.create_session("camera-a")
        manager.close_session("camera-a")
        self.assertIsNone(manager.get_session("camera-a"))
        self.assertEqual(manager.list_active_sessions(), [])


class LiveApiSessionTests(unittest.TestCase):
    def setUp(self):
        live_service.close_all()
        session_manager.close_all()
        self.pipelines = []

        def factory():
            pipeline = FakePipeline()
            self.pipelines.append(pipeline)
            return pipeline

        self.factory_patcher = patch.object(live_service, "_pipeline_factory", factory)
        self.factory_patcher.start()
        self.client_context = TestClient(app)
        self.client = self.client_context.__enter__()

    def tearDown(self):
        self.client_context.__exit__(None, None, None)
        self.factory_patcher.stop()

    def test_websocket_announces_session_tags_telemetry_and_cleans_up_disconnect(self):
        ok, encoded = cv2.imencode(".jpg", np.array([[[44, 55, 0]]], dtype=np.uint8))
        self.assertTrue(ok)
        socket = FakeWebSocket([{"bytes": encoded.tobytes()}])
        asyncio.run(websocket_live_stream(socket))
        started, telemetry = socket.sent
        self.assertEqual(started["event"], "session_started")
        self.assertEqual(json.loads(telemetry)["session_id"], started["session_id"])
        self.assertEqual(json.loads(telemetry)["frame_idx"], 1)
        self.assertEqual(session_manager.list_active_sessions(), [])
        with self.assertRaises(KeyError):
            live_service.process_frame(started["session_id"], None)

    def test_websocket_idle_timeout_closes_and_cleans_up_session(self):
        socket = FakeWebSocket([], timeout=True)
        asyncio.run(websocket_live_stream(socket))
        started = socket.sent[0]
        self.assertEqual(socket.closed_with[0], 1001)
        self.assertEqual(session_manager.list_active_sessions(), [])
        with self.assertRaises(KeyError):
            live_service.process_frame(started["session_id"], None)

    def test_application_shutdown_closes_all_live_state(self):
        session_manager.create_session("shutdown")
        live_service.create_session("shutdown")
        pipeline = self.pipelines[-1]

        self.client_context.__exit__(None, None, None)
        self.client_context = TestClient(app)
        self.client = self.client_context.__enter__()

        self.assertTrue(pipeline.closed)
        self.assertEqual(session_manager.list_active_sessions(), [])
        with self.assertRaises(KeyError):
            live_service.process_frame("shutdown", None)

    def test_rest_calibration_requires_and_updates_matching_session(self):
        first = session_manager.create_session("first")
        second = session_manager.create_session("second")
        live_service.create_session("first")
        live_service.create_session("second")
        payload = {
            "session_id": "first",
            "corners": [{"x": x, "y": y} for x, y in [(1, 2), (3, 4), (5, 6), (7, 8)]],
        }

        response = self.client.post("/api/v1/live/calibrate", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(first.calibrated)
        self.assertFalse(second.calibrated)
        self.assertEqual(self.pipelines[0].corners, [(1, 2), (3, 4), (5, 6), (7, 8)])
        self.assertIsNone(self.pipelines[1].corners)

        payload["session_id"] = "missing"
        self.assertEqual(self.client.post("/api/v1/live/calibrate", json=payload).status_code, 404)


if __name__ == "__main__":
    unittest.main()
