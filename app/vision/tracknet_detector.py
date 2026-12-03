"""Detector bola berbasis TrackNet untuk mode VIDEO (upload).

Interface sama dengan BallDetector: detect(frame) -> (x, y, conf) | None, jadi bisa dipakai
BallTracker tanpa ngubah modul yang dipakai mode live.

TrackNet butuh 3 frame berurutan -> detector ini STATEFUL. Bikin instance baru (atau panggil
reset()) untuk tiap video. Model torch-nya sendiri di-cache, jadi cuma di-load sekali per proses.
"""
import logging
import math
import os
from functools import lru_cache
from typing import Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger(__name__)

IN_W, IN_H = 640, 360


def resolve_device(pref: str = "auto") -> str:
    import torch
    if pref and pref != "auto":
        return pref
    return "cuda" if torch.cuda.is_available() else "cpu"


@lru_cache(maxsize=2)
def load_tracknet(weights_path: str, device: str = "auto"):
    """Load bobot TrackNet sekali saja (di-cache). Raise FileNotFoundError kalau bobot nggak ada."""
    if not os.path.exists(weights_path):
        raise FileNotFoundError(f"Bobot TrackNet tidak ditemukan: {weights_path}")
    import torch
    from app.vision.tracknet_model import BallTrackerNet

    dev = resolve_device(device)
    model = BallTrackerNet()
    state = torch.load(weights_path, map_location=dev)
    model.load_state_dict(state)
    model.to(dev).eval()
    logger.info("TrackNet loaded dari %s di %s", weights_path, dev)
    return model, dev


class TrackNetBallDetector:
    """Wrapper TrackNet dengan postprocess ala TennisProject (yastrebksv):
    heatmap -> threshold -> HoughCircles, pilih lingkaran terdekat dari prediksi sebelumnya (< max_dist px).
    """

    def __init__(self, weights_path: str, device: str = "auto", max_dist: float = 80.0):
        self.model, self.device = load_tracknet(weights_path, device)
        self.max_dist = max_dist
        self.reset()

    def reset(self):
        self._buf = []
        self._prev: Optional[Tuple[float, float]] = None

    def _postprocess(self, output: np.ndarray, sx: float, sy: float) -> Optional[Tuple[float, float]]:
        # Sama dengan TennisProject/ball_detector.py, termasuk cast ke uint8-nya
        fm = (output * 255).reshape((IN_H, IN_W)).astype(np.uint8)
        _, heat = cv2.threshold(fm, 127, 255, cv2.THRESH_BINARY)
        circles = cv2.HoughCircles(heat, cv2.HOUGH_GRADIENT, dp=1, minDist=1, param1=50, param2=2,
                                   minRadius=2, maxRadius=7)
        if circles is None:
            return None
        if self._prev is not None:
            for cx, cy, _ in circles[0]:
                x, y = float(cx * sx), float(cy * sy)
                if math.hypot(x - self._prev[0], y - self._prev[1]) < self.max_dist:
                    return x, y
            return None
        cx, cy, _ = circles[0][0]
        return float(cx * sx), float(cy * sy)

    def detect(self, frame: np.ndarray) -> Optional[Tuple[float, float, float]]:
        import torch

        h, w = frame.shape[:2]
        self._buf.append(cv2.resize(frame, (IN_W, IN_H)))
        self._buf = self._buf[-3:]
        if len(self._buf) < 3:
            return None
        # urutan channel: frame sekarang, sebelumnya, 2 sebelumnya (sesuai training)
        imgs = np.concatenate((self._buf[2], self._buf[1], self._buf[0]), axis=2)
        inp = np.expand_dims(np.rollaxis(imgs.astype(np.float32) / 255.0, 2, 0), 0)
        with torch.no_grad():
            out = self.model(torch.from_numpy(inp).to(self.device))
        output = out.argmax(dim=1).cpu().numpy()
        pred = self._postprocess(output, w / IN_W, h / IN_H)
        self._prev = pred
        # TrackNet nggak ngasih confidence terkalibrasi; 1.0 = "terdeteksi model"
        return None if pred is None else (pred[0], pred[1], 1.0)
