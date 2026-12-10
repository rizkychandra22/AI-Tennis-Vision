"""Deteksi lapangan otomatis untuk mode VIDEO: 14 titik lapangan -> homography -> 4 pojok singles.

Model & logika mengikuti yastrebksv/TennisCourtDetector (bobot models/court_model.pt), ditulis ulang
tanpa sympy/scipy. Hasil get_trans_matrix sudah dicek identik dengan versi aslinya.

Output utama: calibration corners urutan kiri-jauh, kanan-jauh, kanan-dekat, kiri-dekat (pojok singles),
sama dengan format CourtModel.set_homography_from_corners / parameter calibration_corners di API.

Catatan lisensi: repo & bobot TennisCourtDetector tidak mencantumkan lisensi (lihat datasets/README.md).
"""
import logging
import os
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
from app.vision.frame_transform import model_point_to_source, to_landscape_model_frame

logger = logging.getLogger(__name__)

IN_W, IN_H = 640, 360
Pt = Tuple[Optional[float], Optional[float]]

# ---- Geometri lapangan referensi (unit TennisCourtDetector/court_reference.py) ----
_BASE_TOP = ((286, 561), (1379, 561))
_BASE_BOTTOM = ((286, 2935), (1379, 2935))
_NET = ((286, 1748), (1379, 1748))
_LEFT_COURT = ((286, 561), (286, 2935))
_RIGHT_COURT = ((1379, 561), (1379, 2935))
_LEFT_INNER = ((423, 561), (423, 2935))
_RIGHT_INNER = ((1242, 561), (1242, 2935))
_MIDDLE = ((832, 1110), (832, 2386))
_TOP_INNER = ((423, 1110), (1242, 1110))
_BOTTOM_INNER = ((423, 2386), (1242, 2386))

KEY_POINTS = [*_BASE_TOP, *_BASE_BOTTOM, *_LEFT_INNER, *_RIGHT_INNER, *_TOP_INNER, *_BOTTOM_INNER, *_MIDDLE]
COURT_LINES = [_BASE_TOP, _BASE_BOTTOM, _NET, _LEFT_COURT, _RIGHT_COURT, _LEFT_INNER, _RIGHT_INNER,
               _MIDDLE, _TOP_INNER, _BOTTOM_INNER]
COURT_CONF = {
    1: [*_BASE_TOP, *_BASE_BOTTOM],
    2: [_LEFT_INNER[0], _RIGHT_INNER[0], _LEFT_INNER[1], _RIGHT_INNER[1]],
    3: [_LEFT_INNER[0], _RIGHT_COURT[0], _LEFT_INNER[1], _RIGHT_COURT[1]],
    4: [_LEFT_COURT[0], _RIGHT_INNER[0], _LEFT_COURT[1], _RIGHT_INNER[1]],
    5: [*_TOP_INNER, *_BOTTOM_INNER],
    6: [*_TOP_INNER, _LEFT_INNER[1], _RIGHT_INNER[1]],
    7: [_LEFT_INNER[0], _RIGHT_INNER[0], *_BOTTOM_INNER],
    8: [_RIGHT_INNER[0], _RIGHT_COURT[0], _RIGHT_INNER[1], _RIGHT_COURT[1]],
    9: [_LEFT_COURT[0], _LEFT_INNER[0], _LEFT_COURT[1], _LEFT_INNER[1]],
    10: [_TOP_INNER[0], _MIDDLE[0], _BOTTOM_INNER[0], _MIDDLE[1]],
    11: [_MIDDLE[0], _TOP_INNER[1], _MIDDLE[1], _BOTTOM_INNER[1]],
    12: [*_BOTTOM_INNER, _LEFT_INNER[1], _RIGHT_INNER[1]],
}
CONF_IND = {k: [KEY_POINTS.index(p) for p in v] for k, v in COURT_CONF.items()}
REFER_KPS = np.array(KEY_POINTS, dtype=np.float32).reshape((-1, 1, 2))
SINGLES_IDX = [4, 6, 7, 5]          # kiri-jauh, kanan-jauh, kanan-dekat, kiri-dekat
NO_REFINE_IDX = {8, 9, 12}          # sama dengan infer_in_image.py


# --------------------------------------------------------------------------- #
# Postprocess (port dari TennisCourtDetector/postprocess.py)
# --------------------------------------------------------------------------- #
def _heatmap_to_point(heatmap: np.ndarray, low_thresh: int = 170, max_radius: int = 25) -> Pt:
    _, hm = cv2.threshold(heatmap, low_thresh, 255, cv2.THRESH_BINARY)
    circles = cv2.HoughCircles(hm, cv2.HOUGH_GRADIENT, dp=1, minDist=20, param1=50, param2=2,
                               minRadius=10, maxRadius=max_radius)
    if circles is None:
        return None, None
    return float(circles[0][0][0] * 2), float(circles[0][0][1] * 2)  # skala 1280x720


def _line_intersection(l1, l2) -> Optional[Tuple[float, float]]:
    """Titik potong 2 garis tak hingga (pengganti sympy.Line.intersection). None kalau sejajar/berimpit."""
    x1, y1, x2, y2 = [float(v) for v in l1]
    x3, y3, x4, y4 = [float(v) for v in l2]
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < 1e-9:
        return None
    a, b = x1 * y2 - y1 * x2, x3 * y4 - y3 * x4
    return (a * (x3 - x4) - (x1 - x2) * b) / den, (a * (y3 - y4) - (y1 - y2) * b) / den


def _detect_lines(image: np.ndarray):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.threshold(gray, 155, 255, cv2.THRESH_BINARY)[1]
    lines = cv2.HoughLinesP(gray, 1, np.pi / 180, 30, minLineLength=10, maxLineGap=30)
    if lines is None:
        return []
    lines = np.squeeze(lines)
    if len(lines.shape) == 0:
        return []
    if len(lines) == 4 and not isinstance(lines[0], np.ndarray):
        lines = [lines]
    return lines


def _merge_lines(lines):
    lines = sorted(lines, key=lambda item: item[0])
    mask = [True] * len(lines)
    new_lines = []
    for i, line in enumerate(lines):
        if mask[i]:
            for j, s_line in enumerate(lines[i + 1:]):
                if mask[i + j + 1]:
                    x1, y1, x2, y2 = line
                    x3, y3, x4, y4 = s_line
                    if np.hypot(float(x1) - x3, float(y1) - y3) < 20 and np.hypot(float(x2) - x4, float(y2) - y4) < 20:
                        line = np.array([int((x1 + x3) / 2), int((y1 + y3) / 2), int((x2 + x4) / 2),
                                         int((y2 + y4) / 2)], dtype=np.int32)
                        mask[i + j + 1] = False
            new_lines.append(line)
    return new_lines


def _refine_kp(img: np.ndarray, x: float, y: float, crop: int = 40) -> Tuple[float, float]:
    """Geser titik ke perpotongan 2 garis putih terdekat (port refine_kps). Input/output (x, y)."""
    row, col = int(y), int(x)
    h, w = img.shape[:2]
    r0, r1 = max(row - crop, 0), min(h, row + crop)
    c0, c1 = max(col - crop, 0), min(w, col + crop)
    patch = img[r0:r1, c0:c1]
    if patch.size == 0:
        return x, y
    lines = _detect_lines(patch)
    if len(lines) > 1:
        lines = _merge_lines(lines)
        if len(lines) == 2:
            inter = _line_intersection(lines[0], lines[1])
            if inter is not None:
                nr, nc = int(inter[1]), int(inter[0])
                if 0 < nr < patch.shape[0] and 0 < nc < patch.shape[1]:
                    return float(c0 + nc), float(r0 + nr)
    return float(col), float(row)


def get_trans_matrix(points: List[Pt]) -> Optional[np.ndarray]:
    """Coba 12 kombinasi 4 titik, pilih homography (referensi -> gambar) yang paling cocok dengan titik lain."""
    best, best_err = None, np.inf
    for k in range(1, 13):
        inds = CONF_IND[k]
        inters = [points[i] for i in inds]
        if any(p[0] is None or p[1] is None for p in inters):
            continue
        matrix, _ = cv2.findHomography(np.float32(COURT_CONF[k]), np.float32(inters), method=0)
        if matrix is None:
            continue
        trans = cv2.perspectiveTransform(REFER_KPS, matrix).reshape(-1, 2)
        dists = [float(np.hypot(points[i][0] - trans[i][0], points[i][1] - trans[i][1]))
                 for i in range(12) if i not in inds and points[i][0] is not None]
        if not dists:
            continue
        err = float(np.mean(dists))
        if err < best_err:
            best, best_err = matrix, err
    return best


# --------------------------------------------------------------------------- #
# Model
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=2)
def load_court_model(weights_path: str, device: str = "auto"):
    if not os.path.exists(weights_path):
        raise FileNotFoundError(f"Bobot court detector tidak ditemukan: {weights_path}")
    import torch
    from app.vision.tracknet_model import BallTrackerNet
    from app.vision.tracknet_detector import resolve_device

    dev = resolve_device(device)
    model = BallTrackerNet(out_channels=15, in_channels=3)
    model.load_state_dict(torch.load(weights_path, map_location=dev))
    model.to(dev).eval()
    logger.info("Court detector loaded dari %s di %s", weights_path, dev)
    return model, dev


class CourtDetector:
    def __init__(self, weights_path: str, device: str = "auto", refine: bool = True):
        self.model, self.device = load_court_model(weights_path, device)
        self.refine = refine

    def heatmaps(self, frame: np.ndarray) -> np.ndarray:
        """Output model: 15 heatmap (sigmoid) ukuran 360x640."""
        import torch

        img, _ = to_landscape_model_frame(frame, IN_W, IN_H, rotate_portrait=False)
        inp = torch.from_numpy(np.rollaxis(img.astype(np.float32) / 255.0, 2, 0)).unsqueeze(0).to(self.device)
        with torch.no_grad():
            out = self.model(inp)[0].reshape(15, IN_H, IN_W)
        return torch.sigmoid(out).cpu().numpy()

    def detect(self, frame: np.ndarray) -> Optional[Dict]:
        """Return dict {keypoints, corners, matrix, reproj_err_px, found} atau None kalau homography gagal."""
        _, transform = to_landscape_model_frame(frame, IN_W, IN_H, rotate_portrait=False)
        return self.points_from_heatmaps(frame, self.heatmaps(frame), transform)

    def points_from_heatmaps(self, frame: np.ndarray, pred: np.ndarray, transform=None) -> Optional[Dict]:
        if transform is None:
            _, transform = to_landscape_model_frame(frame, IN_W, IN_H, rotate_portrait=False)
        raw: List[Pt] = []
        for k in range(14):
            x, y = _heatmap_to_point((pred[k] * 255).astype(np.uint8))
            if x is not None:
                x, y = model_point_to_source(x / 2.0, y / 2.0, transform)
                if self.refine and k not in NO_REFINE_IDX:
                    x, y = _refine_kp(frame, x, y)
            raw.append((x, y))
        matrix = get_trans_matrix(raw)
        if matrix is None:
            return None
        proj = cv2.perspectiveTransform(REFER_KPS, matrix).reshape(-1, 2)
        errs = [float(np.hypot(p[0] - q[0], p[1] - q[1])) for p, q in zip(raw, proj) if p[0] is not None]
        return {
            "keypoints": [(float(p[0]), float(p[1])) for p in proj],
            "corners": [(float(proj[i][0]), float(proj[i][1])) for i in SINGLES_IDX],
            "matrix": matrix,
            "reproj_err_px": float(np.mean(errs)) if errs else None,
            "found": sum(1 for p in raw if p[0] is not None),
        }


def auto_calibrate(video_path: str, detector: CourtDetector, samples: int = 5) -> Dict:
    """Deteksi lapangan di beberapa frame yang tersebar sepanjang video, ambil median pojoknya.

    jitter_px = rata-rata geser pojok tiap frame dari median. Besar = kamera gerak / deteksi nggak stabil.
    """
    cap = cv2.VideoCapture(video_path)
    corners_all, errs = [], []
    try:
        cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        idxs = sorted(set(np.linspace(0, max(n - 1, 0), num=max(1, samples)).astype(int).tolist()))
        for idx in idxs:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok:
                continue
            res = detector.detect(frame)
            if res is not None:
                corners_all.append(res["corners"])
                if res["reproj_err_px"] is not None:
                    errs.append(res["reproj_err_px"])
    finally:
        cap.release()

    out = {"frames_tried": len(idxs), "frames_ok": len(corners_all), "corners": None,
           "jitter_px": None, "reproj_err_px": float(np.median(errs)) if errs else None}
    if corners_all:
        arr = np.array(corners_all, dtype=np.float64)        # (n, 4, 2)
        med = np.median(arr, axis=0)
        out["corners"] = [(round(float(x), 1), round(float(y), 1)) for x, y in med]
        out["jitter_px"] = round(float(np.mean(np.linalg.norm(arr - med, axis=2))), 2)
    return out
