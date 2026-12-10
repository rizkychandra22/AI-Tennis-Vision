import unittest
from unittest.mock import patch

import numpy as np

from app.vision.frame_transform import model_point_to_source, to_landscape_model_frame
from app.vision.tracknet_detector import IN_H, IN_W, TrackNetBallDetector


class FrameTransformTests(unittest.TestCase):
    def test_upright_letterbox_preserves_portrait_orientation_and_maps_coordinates(self):
        frame = np.zeros((1024, 576, 3), dtype=np.uint8)
        canvas, transform = to_landscape_model_frame(frame, IN_W, IN_H, rotate_portrait=False)

        self.assertEqual(canvas.shape, (IN_H, IN_W, 3))
        self.assertFalse(transform.rotated)
        self.assertGreater(transform.pad_x, 0)
        self.assertEqual(transform.pad_y, 0)

        sx, sy = model_point_to_source(transform.pad_x + 100.0 * transform.scale_x, 250.0 * transform.scale_y, transform)
        self.assertAlmostEqual(sx, 100.0, places=4)
        self.assertAlmostEqual(sy, 250.0, places=4)

    def test_rotated_portrait_round_trips_back_to_source_coordinates(self):
        frame = np.zeros((1024, 576, 3), dtype=np.uint8)
        canvas, transform = to_landscape_model_frame(frame, IN_W, IN_H, rotate_portrait=True)

        self.assertEqual(canvas.shape, (IN_H, IN_W, 3))
        self.assertTrue(transform.rotated)

        # Pick a point in rotated space representing source (150, 300) -> rotated (1023 - 300, 150)
        rx = 1023 - 300
        ry = 150
        mx = transform.pad_x + rx * transform.scale_x
        my = transform.pad_y + ry * transform.scale_y
        sx, sy = model_point_to_source(mx, my, transform)
        self.assertAlmostEqual(sx, 150.0, places=3)
        self.assertAlmostEqual(sy, 300.0, places=3)

    def test_landscape_frame_has_no_padding_and_no_rotation(self):
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        canvas, transform = to_landscape_model_frame(frame, IN_W, IN_H, rotate_portrait=False)

        self.assertEqual(canvas.shape, (IN_H, IN_W, 3))
        self.assertFalse(transform.rotated)
        self.assertEqual(transform.pad_x, 0)
        self.assertEqual(transform.pad_y, 0)
        self.assertAlmostEqual(transform.scale_x, 0.5, places=6)
        self.assertAlmostEqual(transform.scale_y, 0.5, places=6)


class TrackNetGapProtectionTests(unittest.TestCase):
    @staticmethod
    def _heatmap_for_circle(cx: int, cy: int, radius: int = 4) -> np.ndarray:
        yy, xx = np.ogrid[:IN_H, :IN_W]
        mask = ((xx - cx) ** 2 + (yy - cy) ** 2) <= radius ** 2
        return mask.astype(np.uint8).reshape(1, IN_H * IN_W)

    def test_keeps_prev_during_short_gap_and_rejects_far_jump(self):
        outputs = [
            self._heatmap_for_circle(300, 180),  # f=2: initial anchor -> source (600, 360)
            np.zeros((1, IN_H * IN_W), dtype=np.uint8),  # f=3: miss 1
            self._heatmap_for_circle(100, 50),   # f=4: false positive >400 px away -> rejected
            self._heatmap_for_circle(320, 190),  # f=5: real ball within gap tolerance -> accepted
        ]
        idx = {"i": 0}

        def fake_runner(_inp):
            out = outputs[idx["i"]]
            idx["i"] += 1
            return out

        with patch("app.vision.tracknet_detector.load_runner", return_value=(fake_runner, "fake", "cpu")):
            detector = TrackNetBallDetector("unused.pt", max_dist=80.0, max_miss_gap=4)

        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        self.assertIsNone(detector.detect(frame))  # f=0 (warming buffer)
        self.assertIsNone(detector.detect(frame))  # f=1 (warming buffer)

        p2 = detector.detect(frame)  # f=2
        self.assertIsNotNone(p2)
        self.assertAlmostEqual(p2[0], 600.0, delta=4.0)

        self.assertIsNone(detector.detect(frame))  # f=3 miss 1
        self.assertIsNone(detector.detect(frame))  # f=4 far jump rejected (miss 2)

        p5 = detector.detect(frame)  # f=5 re-acquires nearby point (within 80 * 2.0 = 160 px)
        self.assertIsNotNone(p5)
        self.assertAlmostEqual(p5[0], 640.0, delta=4.0)

    def test_resets_prev_after_exceeding_max_miss_gap(self):
        outputs = [
            self._heatmap_for_circle(300, 180),          # anchor
            np.zeros((1, IN_H * IN_W), dtype=np.uint8),  # miss 1
            np.zeros((1, IN_H * IN_W), dtype=np.uint8),  # miss 2 -> exceeds max_miss_gap=1
            self._heatmap_for_circle(80, 60),            # far point now allowed after reset
        ]
        idx = {"i": 0}

        def fake_runner(_inp):
            out = outputs[idx["i"]]
            idx["i"] += 1
            return out

        with patch("app.vision.tracknet_detector.load_runner", return_value=(fake_runner, "fake", "cpu")):
            detector = TrackNetBallDetector("unused.pt", max_dist=80.0, max_miss_gap=1)

        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        detector.detect(frame)
        detector.detect(frame)
        self.assertIsNotNone(detector.detect(frame))
        self.assertIsNone(detector.detect(frame))
        self.assertIsNone(detector.detect(frame))
        self.assertIsNotNone(detector.detect(frame))


if __name__ == "__main__":
    unittest.main()
