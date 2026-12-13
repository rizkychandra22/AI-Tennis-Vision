"""Deteksi bounce CatBoost untuk engine bersama upload dan live.

Ditulis ulang dari logika TennisProject (yastrebksv) tanpa pandas, dan sudah dicek hasilnya
identik dengan versi aslinya. Input: lintasan per frame (x, y) | None. Output: list (frame, x, y).

Fitur per frame (lag 1..2 ke belakang & ke depan): selisih x/y dan rasionya. Skor > threshold = bounce.
Model ini dilatih pakai dataset TrackNet; akurasi di video HP belum divalidasi.
"""
import logging
import math
import os
from functools import lru_cache
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

logger = logging.getLogger(__name__)

NUM_LAGS = 3  # lag 1..NUM_LAGS-1
DEFAULT_COLS = (
    [f"x_diff_{i}" for i in range(1, NUM_LAGS)] + [f"x_diff_inv_{i}" for i in range(1, NUM_LAGS)]
    + [f"x_div_{i}" for i in range(1, NUM_LAGS)] + [f"y_diff_{i}" for i in range(1, NUM_LAGS)]
    + [f"y_diff_inv_{i}" for i in range(1, NUM_LAGS)] + [f"y_div_{i}" for i in range(1, NUM_LAGS)]
)


@lru_cache(maxsize=2)
def load_catboost(model_path: str):
    """Load model CatBoost sekali saja. Raise FileNotFoundError / ImportError kalau nggak tersedia."""
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"Model CatBoost tidak ditemukan: {model_path}")
    import catboost as ctb  # pip install catboost

    model = ctb.CatBoostRegressor()
    model.load_model(model_path)
    names = list(getattr(model, "feature_names_", None) or [])
    cols = names if set(names) == set(DEFAULT_COLS) else list(DEFAULT_COLS)
    logger.info("CatBoost bounce model loaded dari %s", model_path)
    return model, cols


def _smooth(xs: list, ys: list) -> Tuple[list, list]:
    """Isi celah pendek (maks 3 frame berturut) pakai ekstrapolasi CubicSpline dari 5 titik sebelumnya,
    dan buang titik berikutnya kalau loncat > 80 px. Sama dengan TennisProject.smooth_predictions."""
    from scipy.interpolate import CubicSpline

    xs, ys = list(xs), list(ys)
    is_none = [int(x is None) for x in xs]
    interp, counter = 5, 0
    for num in range(interp, len(xs) - 1):
        if not xs[num] and sum(is_none[num - interp:num]) == 0 and counter < 3:
            t = list(range(interp))
            x_ext = float(CubicSpline(t, xs[num - interp:num], bc_type="natural")(interp))
            y_ext = float(CubicSpline(t, ys[num - interp:num], bc_type="natural")(interp))
            xs[num], ys[num], is_none[num] = x_ext, y_ext, 0
            if xs[num + 1] and math.hypot(x_ext - xs[num + 1], y_ext - ys[num + 1]) > 80:
                xs[num + 1], ys[num + 1], is_none[num + 1] = None, None, 1
            counter += 1
        else:
            counter = 0
    return xs, ys


class CatBoostBounceDetector:
    def __init__(self, model_path: str, threshold: float = 0.45, smooth: bool = True):
        self.model, self.cols = load_catboost(model_path)
        self.threshold = threshold
        self.smooth = smooth

    def detect(self, track: Sequence[Optional[Tuple[float, float]]]) -> List[Tuple[int, float, float]]:
        candidates, _ = self.detect_with_diagnostics(track)
        return candidates

    def detect_with_diagnostics(
        self, track: Sequence[Optional[Tuple[float, float]]]
    ) -> Tuple[List[Tuple[int, float, float]], Dict[str, float]]:
        """Return bounce candidates and diagnostics without changing the model threshold."""
        scored, diagnostics = self._detect_scored_with_diagnostics(track)
        return [(f, x, y) for f, x, y, _ in scored], diagnostics

    def detect_scored(self, track: Sequence[Optional[Tuple[float, float]]]) -> List[Tuple[int, float, float, float]]:
        """Sama dengan detect(), plus skor model di frame terpilih: (frame, x, y, skor)."""
        return self._detect_scored_with_diagnostics(track)[0]

    def _detect_scored_with_diagnostics(
        self, track: Sequence[Optional[Tuple[float, float]]]
    ) -> Tuple[List[Tuple[int, float, float, float]], Dict[str, float]]:
        xs = [p[0] if p is not None else None for p in track]
        ys = [p[1] if p is not None else None for p in track]
        if self.smooth:
            xs, ys = _smooth(xs, ys)

        eps = 1e-15
        rows, frames = [], []
        n = len(xs)
        for i in range(n):
            idx = [i - k for k in range(1, NUM_LAGS)] + [i + k for k in range(1, NUM_LAGS)]
            if xs[i] is None or any(j < 0 or j >= n or xs[j] is None for j in idx):
                continue
            f = {}
            for k in range(1, NUM_LAGS):
                xd = abs(xs[i - k] - xs[i])
                yd = ys[i - k] - ys[i]
                xdi = abs(xs[i + k] - xs[i])
                ydi = ys[i + k] - ys[i]
                f[f"x_diff_{k}"], f[f"y_diff_{k}"] = xd, yd
                f[f"x_diff_inv_{k}"], f[f"y_diff_inv_{k}"] = xdi, ydi
                f[f"x_div_{k}"] = abs(xd / (xdi + eps))
                f[f"y_div_{k}"] = yd / (ydi + eps)
            rows.append([f[c] for c in self.cols])
            frames.append(i)
        diagnostics = {
            "observed_points": float(sum(point is not None for point in track)),
            "features_evaluated": float(len(rows)),
            "candidate_count": 0.0,
            "max_score": 0.0,
            "threshold": float(self.threshold),
        }
        if not rows:
            return [], diagnostics

        preds = self.model.predict(np.array(rows, dtype=np.float64))
        diagnostics["max_score"] = float(np.max(preds)) if len(preds) else 0.0
        ind = list(np.where(preds > self.threshold)[0])
        diagnostics["candidate_count"] = float(len(ind))
        if not ind:
            return [], diagnostics
        # gabung kandidat berurutan, ambil skor tertinggi
        keep = [ind[0]]
        for j in range(1, len(ind)):
            if ind[j] - ind[j - 1] != 1:
                keep.append(ind[j])
            elif preds[ind[j]] > preds[ind[j - 1]]:
                keep[-1] = ind[j]
        candidates = [(frames[j], float(xs[frames[j]]), float(ys[frames[j]]), float(preds[j])) for j in keep]
        return candidates, diagnostics
