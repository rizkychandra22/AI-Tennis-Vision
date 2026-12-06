"""
Tahap 1 & 2 - Ukur akurasi deteksi bola & deteksi bounce pakai dataset TrackNet.

Dataset TrackNet = klip rally tenis 1280x720 @30fps, tiap frame punya label:
  file name, visibility (0 = bola nggak ada), x-coordinate, y-coordinate,
  status (0 = terbang, 1 = dipukul, 2 = mantul/bounce)
Download: https://drive.google.com/drive/folders/11r0RUaQHX7I3ANkaYG4jOxXK1OYo01Ut

Script ini NGGAK ngubah kode app. Pipeline-nya sama dengan video_service.py:
detector bola -> (opsional BallTracker lama) -> deteksi bounce.

Tracker (--tracker):
  none       default, sama dengan video_service sekarang: posisi = deteksi asli saja
  repo       BallTracker lama (extrapolasi kecepatan konstan, nggak berhenti selama bola hilang - B02).
             Dipakai buat ngulang angka lama / ngebandingin efeknya.

Detector bola (--detectors):
  repo       BallDetector repo apa adanya (YOLO COCO @640 + fallback warna HSV)
  yolo1280   sama, tapi YOLO di imgsz 1280
  yolo_only  YOLO @640 tanpa fallback HSV
  hsv_only   cuma fallback HSV
  tracknet   TrackNet pretrained, detector yang SAMA dengan app (app/vision/tracknet_detector.py).
             Butuh bobot models/tracknet.pt. Backend: --tracknet-backend (torch/openvino/openvino_int8)

Metode bounce (--bounce):
  repo       BounceDetector.detect_in_batch dari repo (local max pixel-y)
  catboost   model CatBoost models/ctb_regr_bounce.cbm (butuh: pip install catboost)

PERINGATAN: model_best.pt & ctb_regr_bounce.cbm DILATIH pakai dataset TrackNet ini juga.
Skor mereka di sini kemungkinan terlalu bagus (data bocor). Anggap sebagai bukti
"modelnya jalan", bukan angka akurasi final. Angka jujur butuh video yang belum pernah dilihat model.

Yang diukur:
  A. Deteksi bola  -> precision, recall, F1, median error (px)
     (konvensi paper TrackNet: prediksi yang meleset > --tol px dihitung FP)
  B. Bounce dari lintasan hasil detector -> precision, recall, F1
     + berapa "bounce" yang sebenarnya momen PUKULAN (status 1)
  C. Bounce ORACLE: metode bounce dikasih posisi bola ASLI dari label.

Cara pakai (dari folder project, venv aktif):
    python tools/eval_tracknet.py "C:\\path\\ke\\game1" --max-clips 2
    python tools/eval_tracknet.py "C:\\path\\ke\\TrackNet" --games game2,game5 --max-clips 0 --detectors repo,tracknet --bounce repo,catboost

Opsi lain:
    --max-frames 0          batasi frame per klip (0 = semua), buat tes cepat
    --tol 7                 toleransi jarak benar (pixel)
    --bounce-tol 2          toleransi bounce (frame)
    --tracknet-weights PATH bobot TrackNet (default: TRACKNET_WEIGHTS = models/tracknet.pt)
    --tracknet-backend B    torch | openvino | openvino_int8 (default: TRACKNET_BACKEND dari .env)
    --games game2,game5     cuma klip dari folder game ini
    --split test            cuma game di split itu (datasets/prepared/tracknet_splits.json)
    --catboost-model PATH   model bounce CatBoost
    --out eval_output

Output:
    eval_output/results.csv          -> angka per klip x detector x metode bounce
    eval_output/frames_<det>.csv     -> detail per frame (buat debug)
"""
import argparse
import csv
import json
import importlib.util
import math
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import settings  # noqa: E402
from app.vision.ball_detector import BallDetector  # noqa: E402
from app.vision.ball_tracker import BallTracker  # noqa: E402
from app.vision.bounce_detector import BounceDetector  # noqa: E402


# --------------------------------------------------------------------------- #
# Detector varian
# --------------------------------------------------------------------------- #
class Yolo1280Detector(BallDetector):
    """Sama persis dengan BallDetector repo, bedanya YOLO jalan di imgsz=1280."""
    IMGSZ = 1280

    def detect(self, frame):
        if self.model is not None:
            try:
                res = self.model.predict(source=frame, classes=[32], conf=self.conf_threshold,
                                         imgsz=self.IMGSZ, verbose=False)
                if len(res) and len(res[0].boxes):
                    b = res[0].boxes
                    i = int(b.conf.argmax())
                    box = b.xyxy[i].cpu().numpy()
                    return float((box[0] + box[2]) / 2), float((box[1] + box[3]) / 2), float(b.conf[i])
            except Exception as e:  # jangan ditelan diam-diam
                print(f"  [yolo1280] error: {e}")
        return self._color_detect(frame)


class YoloOnlyDetector(BallDetector):
    """YOLO@640 tanpa fallback warna (buat lihat kontribusi HSV)."""

    def _color_detect(self, frame):
        return None


class HsvOnlyDetector(BallDetector):
    """Cuma fallback warna HSV, tanpa YOLO."""

    def __init__(self):  # skip load YOLO
        self.conf_threshold = 0.0
        self.model = None


class TrackNetDetector:
    """TrackNet (yastrebksv) dibungkus dengan interface yang sama: detect(frame) -> (x, y, conf) | None.

    TrackNet butuh 3 frame berurutan, jadi detector ini nyimpen 2 frame sebelumnya.
    Panggil reset() tiap ganti klip. Postprocess-nya mengikuti TennisProject (yastrebksv):
    heatmap -> threshold -> HoughCircles, pilih lingkaran yang dekat prediksi sebelumnya.
    """
    W, H = 640, 360

    def __init__(self, repo_dir, weights, device=None):
        import torch
        repo_dir, weights = Path(repo_dir), Path(weights)
        model_py = repo_dir / "model.py"
        if not model_py.exists():
            sys.exit(f"TrackNet repo nggak ketemu: {model_py}\n"
                     f"Clone dulu: git clone https://github.com/yastrebksv/TrackNet.git  (atau pakai --tracknet-repo)")
        if not weights.exists():
            sys.exit(f"Bobot TrackNet nggak ketemu: {weights}\n"
                     f"Taruh bobot TrackNet di models/tracknet.pt (atau pakai --tracknet-weights)")
        spec = importlib.util.spec_from_file_location("tracknet_model", model_py)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.torch = torch
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model = mod.BallTrackerNet()
        self.model.load_state_dict(torch.load(str(weights), map_location=self.device))
        self.model = self.model.to(self.device).eval()
        print(f"  TrackNet loaded di {self.device}")
        self.reset()

    def reset(self):
        self.buf = []          # frame resize 640x360, maks 3
        self.prev = None       # prediksi sebelumnya (skala asli)
        self.scale_xy = (2.0, 2.0)

    def _postprocess(self, output):
        # Sama dengan TennisProject/ball_detector.py (termasuk cast uint8-nya)
        fm = (output * 255).reshape((self.H, self.W)).astype(np.uint8)
        _, heat = cv2.threshold(fm, 127, 255, cv2.THRESH_BINARY)
        circles = cv2.HoughCircles(heat, cv2.HOUGH_GRADIENT, dp=1, minDist=1, param1=50, param2=2,
                                   minRadius=2, maxRadius=7)
        if circles is None:
            return None
        sx, sy = self.scale_xy
        if self.prev is not None:
            for cx, cy, _ in circles[0]:
                x, y = cx * sx, cy * sy
                if math.hypot(x - self.prev[0], y - self.prev[1]) < 80:
                    return float(x), float(y)
            return None
        cx, cy, _ = circles[0][0]
        return float(cx * sx), float(cy * sy)

    def detect(self, frame):
        h, w = frame.shape[:2]
        self.scale_xy = (w / self.W, h / self.H)
        self.buf.append(cv2.resize(frame, (self.W, self.H)))
        self.buf = self.buf[-3:]
        if len(self.buf) < 3:
            return None
        imgs = np.concatenate((self.buf[2], self.buf[1], self.buf[0]), axis=2)  # (now, prev, preprev)
        inp = np.expand_dims(np.rollaxis(imgs.astype(np.float32) / 255.0, 2, 0), 0)
        with self.torch.no_grad():
            out = self.model(self.torch.from_numpy(inp).float().to(self.device))
        output = out.argmax(dim=1).detach().cpu().numpy()
        pred = self._postprocess(output)
        self.prev = pred
        return None if pred is None else (pred[0], pred[1], 1.0)


def make_detector(name, args):
    if name == "repo":
        return BallDetector()
    if name == "yolo1280":
        return Yolo1280Detector()
    if name == "yolo_only":
        return YoloOnlyDetector()
    if name == "hsv_only":
        return HsvOnlyDetector()
    if name == "tracknet":
        # Detector yang SAMA dengan app (app/vision/tracknet_detector.py), backend bisa dipilih
        from app.vision.tracknet_detector import TrackNetBallDetector
        det = TrackNetBallDetector(args.tracknet_weights, settings.TORCH_DEVICE, backend=args.tracknet_backend,
                                   int8_path=settings.TRACKNET_INT8_MODEL, ov_precision=settings.OPENVINO_PRECISION)
        print(f"  TrackNet backend: {det.backend} ({det.device})")
        return det
    raise ValueError(name)


DETECTOR_NAMES = ["repo", "yolo1280", "yolo_only", "hsv_only", "tracknet"]


# --------------------------------------------------------------------------- #
# Metode bounce
# --------------------------------------------------------------------------- #
def bounce_repo(track):
    """track: list per frame (x, y) | None -> frame bounce, pakai BounceDetector repo."""
    traj = [(i, p[0], p[1]) for i, p in enumerate(track) if p is not None]
    return [b[0] for b in BounceDetector().detect_in_batch(traj)]


class CatBoostBounce:
    """Bounce detector CatBoost ala TennisProject (yastrebksv), ditulis ulang tanpa pandas."""
    THRESHOLD = 0.45
    NUM = 3

    def __init__(self, model_path):
        try:
            import catboost as ctb
        except ImportError:
            sys.exit("catboost belum ke-install. Jalanin: pip install catboost")
        model_path = Path(model_path)
        if not model_path.exists():
            sys.exit(f"Model CatBoost nggak ketemu: {model_path}\n"
                     f"Download ctb_regr_bounce.cbm dari folder Drive, taruh di models/ (atau pakai --catboost-model)")
        self.model = ctb.CatBoostRegressor()
        self.model.load_model(str(model_path))
        names = list(getattr(self.model, "feature_names_", None) or [])
        default = ([f"x_diff_{i}" for i in range(1, self.NUM)] + [f"x_diff_inv_{i}" for i in range(1, self.NUM)]
                   + [f"x_div_{i}" for i in range(1, self.NUM)] + [f"y_diff_{i}" for i in range(1, self.NUM)]
                   + [f"y_diff_inv_{i}" for i in range(1, self.NUM)] + [f"y_div_{i}" for i in range(1, self.NUM)])
        self.cols = names if set(names) == set(default) else default

    @staticmethod
    def _smooth(xs, ys):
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

    def __call__(self, track):
        xs = [p[0] if p is not None else None for p in track]
        ys = [p[1] if p is not None else None for p in track]
        xs, ys = self._smooth(xs, ys)
        eps = 1e-15
        rows, frames = [], []
        n = len(xs)
        for i in range(n):
            idx = [i - k for k in range(1, self.NUM)] + [i + k for k in range(1, self.NUM)]
            if xs[i] is None or any(j < 0 or j >= n or xs[j] is None for j in idx):
                continue
            f = {}
            for k in range(1, self.NUM):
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
        if not rows:
            return []
        preds = self.model.predict(np.array(rows, dtype=np.float64))
        ind = list(np.where(preds > self.THRESHOLD)[0])
        if not ind:
            return []
        keep = [ind[0]]
        for j in range(1, len(ind)):
            if ind[j] - ind[j - 1] != 1:
                keep.append(ind[j])
            elif preds[ind[j]] > preds[ind[j - 1]]:
                keep[-1] = ind[j]
        return [frames[j] for j in keep]


def make_bounce(name, args):
    if name == "repo":
        return bounce_repo
    if name == "catboost":
        return CatBoostBounce(args.catboost_model)
    raise ValueError(name)


BOUNCE_NAMES = ["repo", "catboost"]


# --------------------------------------------------------------------------- #
# Dataset
# --------------------------------------------------------------------------- #
def find_clips(root):
    root = Path(root)
    if root.is_file():
        root = root.parent
    return sorted({p.parent for p in root.rglob("*.csv") if p.name.lower() == "label.csv"})


def _num(v):
    try:
        f = float(v)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


def load_labels(clip_dir):
    path = next(p for p in clip_dir.iterdir() if p.name.lower() == "label.csv")
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        cols = {c.strip().lower(): c for c in reader.fieldnames}

        def col(prefix):
            for k in cols:
                if k.startswith(prefix):
                    return cols[k]
            raise KeyError(f"Kolom '{prefix}...' nggak ketemu di {path}. Kolom yang ada: {list(cols)}")

        c_file, c_vis = col("file"), col("vis")
        c_x, c_y = col("x"), col("y")
        try:
            c_status = col("status")
        except KeyError:
            c_status = col("traj")  # beberapa versi pakai "Trajectory Pattern"
        rows = []
        for r in reader:
            vis = int(_num(r[c_vis]) or 0)
            x, y = _num(r[c_x]), _num(r[c_y])
            present = vis > 0 and x is not None and y is not None
            rows.append({
                "file": r[c_file].strip(),
                "vis": vis,
                "x": x if present else None,
                "y": y if present else None,
                "status": int(_num(r[c_status]) or 0),
            })
    return rows


# --------------------------------------------------------------------------- #
# Metrik
# --------------------------------------------------------------------------- #
def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def match_events(pred, gt, tol):
    """Greedy match frame prediksi ke frame asli dalam +-tol. Return (tp, unmatched_pred, unmatched_gt)."""
    gt_left = sorted(gt)
    unmatched_pred = []
    tp = 0
    for p in sorted(pred):
        best = min(gt_left, key=lambda g: abs(g - p), default=None)
        if best is not None and abs(best - p) <= tol:
            tp += 1
            gt_left.remove(best)
        else:
            unmatched_pred.append(p)
    return tp, unmatched_pred, gt_left


def bounce_eval(pred_frames, rows, tol):
    gt_b = [i for i, r in enumerate(rows) if r["status"] == 2]
    gt_hits = [i for i, r in enumerate(rows) if r["status"] == 1]
    tp, fp_list, fn_list = match_events(pred_frames, gt_b, tol)
    fp_on_hit = sum(1 for p in fp_list if any(abs(p - h) <= tol for h in gt_hits))
    return dict(b_tp=tp, b_fp=len(fp_list), b_fn=len(fn_list), b_fp_on_hit=fp_on_hit,
                b_gt=len(gt_b), b_pred=len(pred_frames))


# --------------------------------------------------------------------------- #
# Run
# --------------------------------------------------------------------------- #
def run_clip(clip, rows, det, args, frame_writer):
    if hasattr(det, "reset"):
        det.reset()
    tracker = BallTracker(detector=det) if args.tracker == "repo" else None
    track, tp, fp, fn, tn, errs = [], 0, 0, 0, 0, []
    n = len(rows) if not args.max_frames else min(len(rows), args.max_frames)
    t0 = time.perf_counter()
    for i in range(n):
        r = rows[i]
        img = cv2.imread(str(clip / r["file"]))
        if img is None:
            print(f"  !! gambar nggak kebaca: {clip / r['file']}")
        if img is None:
            pred = None
        elif tracker is not None:
            pred = tracker.update(img, i)
        else:
            pred = det.detect(img)
        track.append(None if pred is None else (pred[0], pred[1]))
        gt_present = r["x"] is not None
        if gt_present and img is not None:  # label di luar frame = bola nggak kelihatan
            h, w = img.shape[:2]
            gt_present = 0 <= r["x"] < w and 0 <= r["y"] < h
        dist = None
        if pred is not None and gt_present:
            dist = math.hypot(pred[0] - r["x"], pred[1] - r["y"])
            if dist <= args.tol:
                tp += 1
                errs.append(dist)
                outcome = "TP"
            else:
                fp += 1
                outcome = "FP_meleset"
        elif pred is not None:
            fp += 1
            outcome = "FP_nggak_ada_bola"
        elif gt_present:
            fn += 1
            outcome = "FN"
        else:
            tn += 1
            outcome = "TN"
        frame_writer.writerow([clip.parent.name, clip.name, i, r["vis"], r["x"], r["y"], r["status"],
                               None if pred is None else round(pred[0], 1),
                               None if pred is None else round(pred[1], 1),
                               None if dist is None else round(dist, 1), outcome])
        if (i + 1) % 50 == 0:
            print(f"    ...{i + 1}/{n} frame", flush=True)
    elapsed = time.perf_counter() - t0
    det_res = dict(tp=tp, fp=fp, fn=fn, tn=tn, med_err=statistics.median(errs) if errs else None,
                   fps=n / elapsed if elapsed > 0 else 0.0, frames=n)
    return det_res, track, n


def fmt(v, pct=False):
    if v is None:
        return "-"
    return f"{v * 100:5.1f}%" if pct else f"{v:.1f}"


def main():
    ap = argparse.ArgumentParser(description="Evaluasi deteksi bola & bounce di dataset TrackNet")
    ap.add_argument("data", help="folder klip / game / root dataset TrackNet")
    ap.add_argument("--detectors", default="repo,yolo1280")
    ap.add_argument("--bounce", default="repo")
    ap.add_argument("--max-clips", type=int, default=3)
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--tol", type=float, default=7.0)
    ap.add_argument("--bounce-tol", type=int, default=2)
    ap.add_argument("--tracknet-weights", default=settings.TRACKNET_WEIGHTS)
    ap.add_argument("--tracknet-backend", default=settings.TRACKNET_BACKEND,
                    help="torch | openvino | openvino_int8 (default: dari .env / TRACKNET_BACKEND)")
    ap.add_argument("--tracker", default="none", choices=["none", "repo"],
                    help="none = sama dengan video_service (default); repo = BallTracker lama (extrapolasi)")
    ap.add_argument("--games", default=None, help="filter folder game, pisah koma (misal game2,game5)")
    ap.add_argument("--split", default=None, choices=["train", "validation", "test"],
                    help="filter pakai datasets/prepared/tracknet_splits.json (branch development)")
    ap.add_argument("--catboost-model", default=str(ROOT / "models" / "ctb_regr_bounce.cbm"))
    ap.add_argument("--out", default="eval_output")
    args = ap.parse_args()

    # Default path ngikutin struktur branch development, fallback ke lokasi lama
    if args.tracknet_repo is None:
        cands = [ROOT / "datasets" / "tracknet", ROOT.parent / "TrackNet"]
        args.tracknet_repo = str(next((c for c in cands if (c / "model.py").exists()), cands[-1]))
    if args.tracknet_weights is None:
        cands = [ROOT / "models" / "tracknet.pt", ROOT / "models" / "model_best.pt",
                 ROOT / "datasets" / "tracknet" / "tracknet_weights.pt"]
        args.tracknet_weights = str(next((c for c in cands if c.exists()), cands[0]))

    det_names = [d.strip() for d in args.detectors.split(",") if d.strip()]
    bnc_names = [b.strip() for b in args.bounce.split(",") if b.strip()]
    for d in det_names:
        if d not in DETECTOR_NAMES:
            sys.exit(f"Detector '{d}' nggak dikenal. Pilihan: {', '.join(DETECTOR_NAMES)}")
    for b in bnc_names:
        if b not in BOUNCE_NAMES:
            sys.exit(f"Metode bounce '{b}' nggak dikenal. Pilihan: {', '.join(BOUNCE_NAMES)}")

    clips = find_clips(args.data)
    if not clips:
        sys.exit(f"Nggak ada Label.csv di bawah {args.data}. Pastikan foldernya hasil extract dataset TrackNet.")
    games = None
    if args.games:
        games = {g.strip() for g in args.games.split(",") if g.strip()}
    if args.split:
        split_file = ROOT / "datasets" / "prepared" / "tracknet_splits.json"
        if not split_file.exists():
            sys.exit(f"{split_file} nggak ada (merge branch development dulu), atau pakai --games")
        mapping = json.loads(split_file.read_text(encoding="utf-8"))["group_to_split"]
        sel = {g for g, sp in mapping.items() if sp == args.split}
        games = sel if games is None else games & sel
    if games is not None:
        clips = [c for c in clips if c.parent.name in games]
        if not clips:
            sys.exit(f"Nggak ada klip dari game {sorted(games)} di {args.data}")
    if args.max_clips:
        clips = clips[:args.max_clips]
    print(f"{len(clips)} klip: " + ", ".join(f"{c.parent.name}/{c.name}" for c in clips))

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    print("Load metode bounce...")
    bouncers = {b: make_bounce(b, args) for b in bnc_names}
    print("Load detector...")
    detectors = {d: make_detector(d, args) for d in det_names}
    labels = {clip: load_labels(clip) for clip in clips}

    det_rows, bnc_rows = [], []
    for d in det_names:
        with open(out / f"frames_{d}.csv", "w", newline="", encoding="utf-8") as ff:
            fw = csv.writer(ff)
            fw.writerow(["game", "clip", "frame", "gt_vis", "gt_x", "gt_y", "status",
                         "pred_x", "pred_y", "dist_px", "outcome"])
            for clip in clips:
                rows = labels[clip]
                cname = f"{clip.parent.name}/{clip.name}"
                n_show = len(rows) if not args.max_frames else min(len(rows), args.max_frames)
                print(f"[{d}] {cname} ({n_show} frame)...", flush=True)
                r, track, n = run_clip(clip, rows, detectors[d], args, fw)
                r.update(detector=d, clip=cname)
                det_rows.append(r)
                p, rc, f1 = prf(r["tp"], r["fp"], r["fn"])
                line = f"    bola: P={fmt(p, 1)} R={fmt(rc, 1)} F1={fmt(f1, 1)} | {r['fps']:.1f} fps"
                for b in bnc_names:
                    br = bounce_eval(bouncers[b](track), rows[:n], args.bounce_tol)
                    br.update(source=d, method=b, clip=cname)
                    bnc_rows.append(br)
                    line += f" | bounce[{b}]: {br['b_tp']}/{br['b_gt']} benar, {br['b_fp']} salah"
                print(line)

    # ORACLE: posisi bola asli
    for clip in clips:
        rows = labels[clip]
        n = len(rows) if not args.max_frames else min(len(rows), args.max_frames)
        gt_track = [(r["x"], r["y"]) if r["x"] is not None else None for r in rows[:n]]
        for b in bnc_names:
            br = bounce_eval(bouncers[b](gt_track), rows[:n], args.bounce_tol)
            br.update(source="ORACLE", method=b, clip=f"{clip.parent.name}/{clip.name}")
            bnc_rows.append(br)

    # ---------------- simpan CSV ----------------
    with open(out / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["type", "source", "method", "clip", "frames", "tp", "fp", "fn", "tn", "precision", "recall",
                    "f1", "med_err", "fps", "b_gt", "b_pred", "b_tp", "b_fp", "b_fn", "b_fp_on_hit"])
        for r in det_rows:
            p, rc, f1 = prf(r["tp"], r["fp"], r["fn"])
            w.writerow(["ball", r["detector"], "", r["clip"], r["frames"], r["tp"], r["fp"], r["fn"], r["tn"],
                        round(p, 4), round(rc, 4), round(f1, 4), r["med_err"], round(r["fps"], 2),
                        "", "", "", "", "", ""])
        for r in bnc_rows:
            p, rc, f1 = prf(r["b_tp"], r["b_fp"], r["b_fn"])
            w.writerow(["bounce", r["source"], r["method"], r["clip"], "", "", "", "", "",
                        round(p, 4), round(rc, 4), round(f1, 4), "", "",
                        r["b_gt"], r["b_pred"], r["b_tp"], r["b_fp"], r["b_fn"], r["b_fp_on_hit"]])

    # ---------------- ringkasan total ----------------
    def total(rs, keys):
        return {k: sum(r.get(k, 0) or 0 for r in rs) for k in keys}

    bar = "=" * 78
    print(f"\n{bar}\nTOTAL ({len(clips)} klip, toleransi {args.tol:g} px, bounce +-{args.bounce_tol} frame, "
          f"tracker {args.tracker})\n{bar}")
    summary = {
        "clips": [f"{c.parent.name}/{c.name}" for c in clips],
        "frames": sum(r["frames"] for r in det_rows if r["detector"] == det_names[0]),
        "tol_px": args.tol, "bounce_tol_frames": args.bounce_tol, "tracker": args.tracker,
        "tracknet_backend": args.tracknet_backend if "tracknet" in det_names else None,
        "ball": {}, "bounce": {},
    }
    print("A. DETEKSI BOLA")
    print(f"{'detector':12s} {'P':>8s} {'R':>8s} {'F1':>8s} {'err med px':>11s} {'fps':>7s}")
    for d in det_names:
        rs = [r for r in det_rows if r["detector"] == d]
        t = total(rs, ["tp", "fp", "fn"])
        p, rc, f1 = prf(t["tp"], t["fp"], t["fn"])
        errs = [r["med_err"] for r in rs if r["med_err"] is not None]
        fps = statistics.mean([r["fps"] for r in rs]) if rs else 0
        print(f"{d:12s} {fmt(p, 1):>8s} {fmt(rc, 1):>8s} {fmt(f1, 1):>8s} "
              f"{fmt(statistics.median(errs)) if errs else '-':>11s} {fps:7.1f}")
        summary["ball"][d] = {**t, "precision": round(p, 4), "recall": round(rc, 4), "f1": round(f1, 4),
                              "median_err_px": round(statistics.median(errs), 2) if errs else None,
                              "fps": round(fps, 2)}

    print("\nB. BOUNCE  (sumber posisi bola x metode bounce)")
    print(f"{'sumber':12s} {'metode':10s} {'P':>8s} {'R':>8s} {'F1':>8s} {'benar/asli':>11s} {'@pukulan':>9s}")
    for src in det_names + ["ORACLE"]:
        for b in bnc_names:
            rs = [r for r in bnc_rows if r["source"] == src and r["method"] == b]
            t = total(rs, ["b_tp", "b_fp", "b_fn", "b_fp_on_hit", "b_gt"])
            p, rc, f1 = prf(t["b_tp"], t["b_fp"], t["b_fn"])
            print(f"{src:12s} {b:10s} {fmt(p, 1):>8s} {fmt(rc, 1):>8s} {fmt(f1, 1):>8s} "
                  f"{str(t['b_tp']) + '/' + str(t['b_gt']):>11s} {t['b_fp_on_hit']:>9d}")
            summary["bounce"][f"{src}+{b}"] = {**t, "precision": round(p, 4), "recall": round(rc, 4),
                                               "f1": round(f1, 4)}

    print("\nCara baca:")
    print("  - P/R/F1 bola : seberapa sering posisi bola ketemu & akurat (<= tol px)")
    print("  - @pukulan    : 'bounce' palsu yang ternyata momen bola dipukul raket (status 1)")
    print("  - ORACLE      : metode bounce dikasih posisi bola SEMPURNA dari label")
    if "tracknet" in det_names or "catboost" in bnc_names:
        print("  - INGAT: TrackNet & CatBoost dilatih pakai dataset ini -> skornya kemungkinan terlalu bagus.")
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nCSV: {(out / 'results.csv').resolve()}")
    print(f"Ringkasan: {(out / 'summary.json').resolve()}")


if __name__ == "__main__":
    main()
