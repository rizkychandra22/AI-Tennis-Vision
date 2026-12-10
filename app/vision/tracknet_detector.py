"""Detector bola berbasis TrackNet untuk mode VIDEO (upload).

Backend inference bisa dipilih (TRACKNET_BACKEND): torch | openvino | openvino_int8.
Ukur dulu kecepatan & akurasinya di mesin target pakai tools/bench_tracknet.py.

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
from app.vision.frame_transform import model_point_to_source, to_landscape_model_frame

logger = logging.getLogger(__name__)

IN_W, IN_H = 640, 360


def resolve_device(pref: str = "auto") -> str:
    import torch
    if pref and pref != "auto":
        return pref
    return "cuda" if torch.cuda.is_available() else "cpu"


@lru_cache(maxsize=2)
def load_tracknet(weights_path: str, device: str = "auto"):
    """Load bobot TrackNet (PyTorch) sekali saja (di-cache). Raise FileNotFoundError kalau bobot nggak ada."""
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


# --------------------------------------------------------------------------- #
# Backend: semua runner menerima input (1, 9, 360, 640) float32 dan
# mengembalikan argmax heatmap (1, 230400) -> postprocess-nya sama persis.
# --------------------------------------------------------------------------- #
def argmax_wrapper(model):
    """Model + argmax di dalam graph (output kecil, dipakai juga buat export OpenVINO/INT8)."""
    import torch

    class _ArgmaxNet(torch.nn.Module):
        def __init__(self, net):
            super().__init__()
            self.net = net

        def forward(self, x):
            return self.net(x).argmax(dim=1)

    return _ArgmaxNet(model).eval()


def openvino_fp32_path(weights_path: str) -> str:
    return os.path.splitext(weights_path)[0] + "_ov_fp32.xml"


def export_openvino_fp32(weights_path: str, xml_path: Optional[str] = None) -> str:
    """Konversi bobot PyTorch -> OpenVINO IR (fp32, tanpa kompresi fp16)."""
    import torch
    import openvino as ov

    xml_path = xml_path or openvino_fp32_path(weights_path)
    model, _ = load_tracknet(weights_path, "cpu")
    ovm = ov.convert_model(argmax_wrapper(model), example_input=torch.zeros(1, 9, IN_H, IN_W))
    ov.save_model(ovm, xml_path, compress_to_fp16=False)
    logger.info("TrackNet OpenVINO fp32 disimpan di %s", xml_path)
    return xml_path


def build_openvino_int8(weights_path: str, calib_inputs, xml_path: str) -> str:
    """Kuantisasi INT8 (NNCF post-training) pakai contoh input kalibrasi (list array (1,9,360,640))."""
    import torch
    import openvino as ov
    import nncf  # pip install nncf

    model, _ = load_tracknet(weights_path, "cpu")
    ovm = ov.convert_model(argmax_wrapper(model), example_input=torch.zeros(1, 9, IN_H, IN_W))
    q = nncf.quantize(ovm, nncf.Dataset(list(calib_inputs)), subset_size=len(calib_inputs))
    ov.save_model(q, xml_path)
    logger.info("TrackNet OpenVINO INT8 disimpan di %s", xml_path)
    return xml_path


@lru_cache(maxsize=4)
def load_runner(weights_path: str, device: str = "auto", backend: str = "torch",
                int8_path: str = "models/tracknet_ov_int8.xml", ov_precision: str = "f32"):
    """Return (run, backend, device). run(inp) -> argmax (1, 230400).

    backend:
      torch          PyTorch (default, perilaku sama dengan versi awal)
      openvino       OpenVINO fp32; IR dibuat otomatis dari bobot .pt (sekali, di-cache di models/)
      openvino_int8  OpenVINO INT8; file IR dibuat dulu pakai tools/bench_tracknet.py
    """
    backend = (backend or "torch").lower()
    if backend == "torch":
        import torch
        model, dev = load_tracknet(weights_path, device)

        def run_torch(inp: np.ndarray) -> np.ndarray:
            with torch.inference_mode():
                return model(torch.from_numpy(inp).to(dev)).argmax(dim=1).cpu().numpy()

        return run_torch, "torch", dev

    if backend in ("openvino", "openvino_int8"):
        import openvino as ov  # pip install openvino

        if backend == "openvino":
            xml = openvino_fp32_path(weights_path)
            if not os.path.exists(weights_path):
                raise FileNotFoundError(f"Bobot TrackNet tidak ditemukan: {weights_path}")
            if not os.path.exists(xml) or os.path.getmtime(xml) < os.path.getmtime(weights_path):
                export_openvino_fp32(weights_path, xml)
        else:
            xml = int8_path
            if not os.path.exists(xml):
                raise FileNotFoundError(f"Model INT8 belum ada: {xml}. Buat dulu pakai tools/bench_tracknet.py")
        compiled = ov.Core().compile_model(
            xml, "CPU", {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_PRECISION_HINT": ov_precision})
        out = compiled.output(0)

        def run_ov(inp: np.ndarray) -> np.ndarray:
            return np.asarray(compiled(inp)[out]).reshape(1, -1)

        logger.info("TrackNet backend %s (%s)", backend, xml)
        label = "cpu-openvino-int8" if backend == "openvino_int8" else f"cpu-openvino-{ov_precision}"
        return run_ov, backend, label

    raise ValueError(f"TRACKNET_BACKEND tidak dikenal: {backend} (pilihan: torch, openvino, openvino_int8)")


class TrackNetBallDetector:
    """Wrapper TrackNet dengan postprocess ala TennisProject (yastrebksv):
    heatmap -> threshold -> HoughCircles, pilih lingkaran terdekat dari prediksi sebelumnya (< max_dist px).
    """

    def __init__(self, weights_path: str, device: str = "auto", max_dist: float = 80.0,
                 backend: str = "torch", int8_path: str = "models/tracknet_ov_int8.xml",
                 ov_precision: str = "f32", max_miss_gap: int = 4):
        self._run, self.backend, self.device = load_runner(weights_path, device, backend, int8_path, ov_precision)
        self.max_dist = max_dist
        self.max_miss_gap = max(0, max_miss_gap)
        self.reset()

    def reset(self):
        self._buf = []
        self._prev: Optional[Tuple[float, float]] = None
        self._miss_streak: int = 0

    def _postprocess(self, output: np.ndarray, transform) -> Optional[Tuple[float, float]]:
        # Sama dengan TennisProject/ball_detector.py, termasuk cast ke uint8-nya
        fm = (output * 255).reshape((IN_H, IN_W)).astype(np.uint8)
        _, heat = cv2.threshold(fm, 127, 255, cv2.THRESH_BINARY)
        circles = cv2.HoughCircles(heat, cv2.HOUGH_GRADIENT, dp=1, minDist=1, param1=50, param2=2,
                                   minRadius=2, maxRadius=7)
        if circles is None:
            return None
        if self._prev is not None:
            allowed_dist = self.max_dist * (1.0 + 0.5 * self._miss_streak)
            for cx, cy, _ in circles[0]:
                x, y = model_point_to_source(float(cx), float(cy), transform)
                if math.hypot(x - self._prev[0], y - self._prev[1]) < allowed_dist:
                    return x, y
            return None
        cx, cy, _ = circles[0][0]
        return model_point_to_source(float(cx), float(cy), transform)

    def detect(self, frame: np.ndarray) -> Optional[Tuple[float, float, float]]:
        model_frame, transform = to_landscape_model_frame(frame, IN_W, IN_H, rotate_portrait=True)
        self._buf.append(model_frame)
        self._buf = self._buf[-3:]
        if len(self._buf) < 3:
            return None
        # urutan channel: frame sekarang, sebelumnya, 2 sebelumnya (sesuai training)
        imgs = np.concatenate((self._buf[2], self._buf[1], self._buf[0]), axis=2)
        inp = np.ascontiguousarray(np.expand_dims(np.rollaxis(imgs.astype(np.float32) / 255.0, 2, 0), 0))
        output = self._run(inp)
        pred = self._postprocess(output, transform)
        if pred is not None:
            self._prev = pred
            self._miss_streak = 0
        else:
            self._miss_streak += 1
            if self._miss_streak > self.max_miss_gap:
                self._prev = None
        # TrackNet nggak ngasih confidence terkalibrasi; 1.0 = "terdeteksi model"
        return None if pred is None else (pred[0], pred[1], 1.0)
