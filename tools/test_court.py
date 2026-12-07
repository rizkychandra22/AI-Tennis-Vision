"""
Tes deteksi lapangan otomatis (TennisCourtDetector, yastrebksv) -> 14 titik lapangan + homography.

Tujuan: ganti kalibrasi manual 4 pojok (atau tebakan default di court.py) dengan deteksi otomatis.
Script ini NGGAK ngubah kode app.

Persiapan:
  1. Clone repo-nya di SEBELAH folder project (bukan di dalam):
       cd C:\\Users\\noahzkiel
       git clone https://github.com/yastrebksv/TennisCourtDetector.git
  2. Bobot model (dari README TennisCourtDetector) taruh di folder models/,
     nama file-nya bebas asal mengandung kata "court" (misal models/court_model.pt),
     atau kasih path manual pakai --court-weights.

MODE 1 - cek visual + ambil calibration_corners (gambar / folder gambar / video):
    python tools/test_court.py "C:\\path\\ke\\game1\\Clip1"
    python tools/test_court.py "C:\\path\\ke\\video.mp4" --samples 5
  Output (folder court_output/):
    - court_XXX.jpg     : 14 titik (merah), garis lapangan hasil homography (hijau),
                          4 pojok singles (biru)
    - court_results.json: titik, matrix homography, dan calibration_corners per gambar
  calibration_corners bisa langsung dipakai di POST /api/v1/analysis/analyze

MODE 2 - ukur akurasi pakai dataset court (folder yang isinya images/ + data_val.json):
    python tools/test_court.py --dataset "C:\\path\\ke\\data" --max-images 50
  Hasilnya tabel precision / accuracy / median jarak (px) untuk 4 varian postprocess,
  dengan aturan yang sama kayak README TennisCourtDetector (benar kalau jarak < 7 px).
  Catatan: split val nggak dipakai buat training, tapi dipakai buat milih checkpoint.

Opsi:
    --samples 5            jumlah frame yang diambil dari folder/video
    --court-repo PATH      folder clone TennisCourtDetector (default: di sebelah project)
    --court-weights PATH   file bobot (default: cari models/*court*.pt)
    --split val            split dataset buat mode 2 (val/train)
    --out court_output
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp"}

# Urutan 14 titik CourtReference (TennisCourtDetector)
KP_NAMES = ["baseline jauh kiri (doubles)", "baseline jauh kanan (doubles)",
            "baseline dekat kiri (doubles)", "baseline dekat kanan (doubles)",
            "singles kiri x baseline jauh", "singles kiri x baseline dekat",
            "singles kanan x baseline jauh", "singles kanan x baseline dekat",
            "service line jauh kiri", "service line jauh kanan",
            "service line dekat kiri", "service line dekat kanan",
            "center service jauh", "center service dekat"]
# Pojok singles, urutan sama dengan calibration_corners repo: kiri-jauh, kanan-jauh, kanan-dekat, kiri-dekat
SINGLES_IDX = [4, 6, 7, 5]


class CourtModel:
    """Bungkus model + postprocess TennisCourtDetector. Import langsung dari folder clone-nya."""
    W, H = 640, 360

    def __init__(self, repo_dir, weights):
        repo_dir = Path(repo_dir)
        if not (repo_dir / "tracknet.py").exists():
            sys.exit(f"TennisCourtDetector nggak ketemu di: {repo_dir}\n"
                     f"Clone dulu: git clone https://github.com/yastrebksv/TennisCourtDetector.git "
                     f"(atau pakai --court-repo)")
        if not hasattr(np, "Inf"):  # homography.py pakai np.Inf (dihapus di NumPy 2)
            np.Inf = np.inf
        sys.path.insert(0, str(repo_dir))
        import torch
        import torch.nn.functional as F
        from tracknet import BallTrackerNet
        from postprocess import postprocess, refine_kps
        from court_reference import CourtReference
        self.torch, self.F = torch, F
        self.postprocess, self.refine_kps = postprocess, refine_kps
        self.ref = CourtReference()
        self.refer_kps = np.array(self.ref.key_points, dtype=np.float32).reshape((-1, 1, 2))
        # index 4 titik untuk tiap 12 konfigurasi homography (sama dengan homography.py)
        self.conf_ind = {k: [self.ref.key_points.index(p) for p in self.ref.court_conf[k][:4]]
                         for k in range(1, 13)}
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = BallTrackerNet(out_channels=15)
        self.model.load_state_dict(torch.load(str(weights), map_location=self.device))
        self.model = self.model.to(self.device).eval()
        print(f"Court model loaded di {self.device} ({weights})")

    def heatmaps(self, image):
        img = cv2.resize(image, (self.W, self.H))
        inp = self.torch.tensor(np.rollaxis(img.astype(np.float32) / 255.0, 2, 0)).unsqueeze(0)
        with self.torch.no_grad():
            out = self.model(inp.float().to(self.device))[0]
        return self.F.sigmoid(out).detach().cpu().numpy()

    def detect(self, image, pred, refine=True):
        """Titik mentah dari heatmap (+ refine opsional) dan matrix homography ref->gambar | None.
        Sama dengan infer_in_image.py, cuma skala diikutin ke ukuran gambar asli."""
        sx, sy = image.shape[1] / 1280.0, image.shape[0] / 720.0  # postprocess ngasih koordinat skala 1280x720
        pts = []
        for k in range(14):
            heat = (pred[k] * 255).astype(np.uint8)
            x, y = self.postprocess(heat, low_thresh=170, max_radius=25)
            if x is not None and y is not None:
                x, y = float(x) * sx, float(y) * sy
                if refine and k not in [8, 12, 9]:
                    try:
                        x, y = self.refine_kps(image, int(y), int(x))
                        x, y = float(x), float(y)
                    except Exception:
                        pass
            pts.append((x, y) if x is not None and y is not None else (None, None))
        return pts, self.get_trans_matrix(pts)

    def get_trans_matrix(self, points):
        """Sama dengan TennisCourtDetector/homography.py, tapi jarak dihitung pakai numpy.
        (Versi aslinya ngirim titik bentuk (1,2) ke scipy.distance.euclidean -> error di scipy 1.17.)
        Coba 12 kombinasi 4 titik, pilih matrix yang paling cocok dengan titik-titik lainnya."""
        best, best_err = None, np.inf
        for k in range(1, 13):
            inds = self.conf_ind[k]
            inters = [points[i] for i in inds]
            if any(p[0] is None or p[1] is None for p in inters):
                continue
            matrix, _ = cv2.findHomography(np.float32(self.ref.court_conf[k]), np.float32(inters), method=0)
            if matrix is None:
                continue
            trans = cv2.perspectiveTransform(self.refer_kps, matrix).reshape(-1, 2)
            dists = [float(np.hypot(points[i][0] - trans[i][0], points[i][1] - trans[i][1]))
                     for i in range(12) if i not in inds and points[i][0] is not None]
            if not dists:
                continue
            err = float(np.mean(dists))
            if err < best_err:
                best, best_err = matrix, err
        return best

    def project(self, matrix):
        """14 titik referensi diproyeksikan ke gambar pakai homography."""
        proj = cv2.perspectiveTransform(self.refer_kps, matrix)
        return [(float(p[0][0]), float(p[0][1])) for p in proj]


# --------------------------------------------------------------------------- #
# Helper
# --------------------------------------------------------------------------- #
def find_weights(arg):
    if arg:
        p = Path(arg)
        if not p.exists():
            sys.exit(f"Bobot nggak ketemu: {p}")
        return p
    models = ROOT / "models"
    cands = sorted(models.glob("*court*.pt")) + sorted(models.glob("*court*.pth"))
    if len(cands) == 1:
        return cands[0]
    allpt = sorted(models.glob("*.pt")) + sorted(models.glob("*.pth"))
    sys.exit("Bobot court model nggak bisa ditentukan otomatis.\n"
             f"File .pt di {models}: {[p.name for p in allpt] or '(kosong)'}\n"
             "Rename bobot court jadi models/court_model.pt, atau pakai --court-weights PATH")


def collect_images(path, samples):
    """Return list of (nama, gambar BGR)."""
    p = Path(path)
    if p.is_file() and p.suffix.lower() in VIDEO_EXT:
        cap = cv2.VideoCapture(str(p))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        out = []
        for idx in sorted(set(np.linspace(0, max(n - 1, 0), num=max(1, samples)).astype(int).tolist())):
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if ok:
                out.append((f"{p.stem}_f{idx:05d}", frame))
        cap.release()
        return out
    if p.is_file():
        img = cv2.imread(str(p))
        return [(p.stem, img)] if img is not None else []
    files = sorted(f for f in p.iterdir() if f.suffix.lower() in IMAGE_EXT) if p.is_dir() else []
    if not files:
        return []
    pick = sorted(set(np.linspace(0, len(files) - 1, num=min(samples, len(files))).astype(int).tolist()))
    return [(f"{p.name}_{files[i].stem}", cv2.imread(str(files[i]))) for i in pick]


def reproj_error(points_raw, matrix, refer_kps):
    """Rata-rata jarak titik hasil deteksi mentah vs titik hasil homography (px). Kecil = konsisten."""
    if matrix is None:
        return None
    proj = cv2.perspectiveTransform(refer_kps, matrix)
    d = [float(np.hypot(px - q[0][0], py - q[0][1])) for (px, py), q in zip(points_raw, proj) if px is not None]
    return statistics.mean(d) if d else None


def draw(image, pts, matrix, ref):
    vis = image.copy()
    if matrix is not None:
        for line in [ref.baseline_top, ref.baseline_bottom, ref.net, ref.left_court_line, ref.right_court_line,
                     ref.left_inner_line, ref.right_inner_line, ref.middle_line, ref.top_inner_line,
                     ref.bottom_inner_line]:
            seg = cv2.perspectiveTransform(np.array(line, np.float32).reshape(-1, 1, 2), matrix).reshape(-1, 2)
            cv2.line(vis, tuple(int(v) for v in seg[0]), tuple(int(v) for v in seg[1]), (0, 220, 0), 2, cv2.LINE_AA)
    for i, (x, y) in enumerate(pts):
        if x is None:
            continue
        col = (255, 120, 0) if i in SINGLES_IDX else (0, 0, 255)
        cv2.circle(vis, (int(x), int(y)), 6, col, -1)
        cv2.putText(vis, str(i), (int(x) + 6, int(y) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
        cv2.putText(vis, str(i), (int(x) + 6, int(y) - 6), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1)
    status = "homography OK" if matrix is not None else "homography GAGAL (titik kurang)"
    cv2.rectangle(vis, (0, 0), (vis.shape[1], 28), (0, 0, 0), -1)
    cv2.putText(vis, f"{status} | merah=titik, biru=pojok singles, hijau=garis hasil homography",
                (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    return vis


# --------------------------------------------------------------------------- #
# Mode 1: visual + calibration_corners
# --------------------------------------------------------------------------- #
def run_visual(cm, args):
    items = collect_images(args.input, args.samples)
    if not items:
        sys.exit(f"Nggak ada gambar/video yang kebaca di: {args.input}")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    results, corners_all = [], []
    for name, img in items:
        t0 = time.perf_counter()
        pred = cm.heatmaps(img)
        raw, matrix = cm.detect(img, pred, refine=True)
        pts = cm.project(matrix) if matrix is not None else raw
        dt = time.perf_counter() - t0
        n_found = sum(1 for x, _ in raw if x is not None)
        err = reproj_error(raw, matrix, cm.refer_kps)
        corners = None
        if matrix is not None:
            corners = [[round(pts[i][0], 1), round(pts[i][1], 1)] for i in SINGLES_IDX]
            corners_all.append(corners)
        cv2.imwrite(str(out / f"court_{name}.jpg"), draw(img, pts, matrix, cm.ref))
        results.append({
            "image": name, "size": [img.shape[1], img.shape[0]], "keypoints_found": n_found,
            "keypoints": [None if x is None else [round(x, 1), round(y, 1)] for x, y in pts],
            "homography_ref_to_image": None if matrix is None else np.round(matrix, 6).tolist(),
            "reprojection_error_px": None if err is None else round(err, 2),
            "calibration_corners": corners, "seconds": round(dt, 2),
        })
        print(f"{name}: {n_found}/14 titik, homography {'OK' if matrix is not None else 'GAGAL'}, "
              f"error konsistensi {('%.1f px' % err) if err is not None else '-'}, {dt:.1f} s")
        if corners:
            print(f"   calibration_corners = {json.dumps(corners)}")

    (out / "court_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    if len(corners_all) >= 2:
        arr = np.array(corners_all)  # (n, 4, 2)
        jitter = float(np.mean(np.linalg.norm(arr - arr.mean(axis=0), axis=2)))
        print(f"\nStabilitas pojok antar frame: rata-rata geser {jitter:.1f} px dari posisi rata-rata "
              f"(kamera diam idealnya < 3 px)")
        print(f"calibration_corners rata-rata = {json.dumps(np.round(arr.mean(axis=0), 1).tolist())}")
    print(f"\nGambar & court_results.json ada di: {out.resolve()}")
    print("Urutan calibration_corners: kiri-jauh, kanan-jauh, kanan-dekat, kiri-dekat (pojok lapangan singles)")


# --------------------------------------------------------------------------- #
# Mode 2: evaluasi pakai dataset court
# --------------------------------------------------------------------------- #
def in_img(x, y, w=1280, h=720):
    return x is not None and y is not None and 0 <= x <= w and 0 <= y <= h


def run_dataset(cm, args):
    root = Path(args.dataset)
    js = root / f"data_{args.split}.json"
    if not js.exists():
        cand = list(root.rglob(f"data_{args.split}.json"))
        if not cand:
            sys.exit(f"data_{args.split}.json nggak ketemu di bawah {root}")
        js = cand[0]
        root = js.parent
    data = json.loads(js.read_text(encoding="utf-8"))
    img_dir = root / "images"
    if args.max_images:
        idx = np.linspace(0, len(data) - 1, num=min(args.max_images, len(data))).astype(int)
        data = [data[i] for i in sorted(set(idx.tolist()))]
    print(f"Evaluasi {len(data)} gambar dari {js.name}")

    variants = {"model saja": (False, False), "+ refine kps": (True, False),
                "+ homography": (False, True), "+ refine + homography": (True, True)}
    stats = {v: dict(tp=0, fp=0, fn=0, tn=0, d=[]) for v in variants}
    t0 = time.perf_counter()
    for k, item in enumerate(data):
        p = img_dir / f"{item['id']}.png"
        if not p.exists():
            alt = list(img_dir.glob(f"{item['id']}.*"))
            p = alt[0] if alt else p
        img = cv2.imread(str(p))
        if img is None:
            print(f"  !! gambar nggak kebaca: {p}")
            continue
        h, w = img.shape[:2]
        pred = cm.heatmaps(img)
        detected = {r: cm.detect(img, pred, refine=r) for r in (False, True)}
        for v, (refine, homo) in variants.items():
            raw, matrix = detected[refine]
            pts = cm.project(matrix) if (homo and matrix is not None) else raw
            s = stats[v]
            for (xp, yp), (xg, yg) in zip(pts, item["kps"]):
                pin, gin = in_img(xp, yp, w, h), in_img(xg, yg, w, h)
                if pin and gin:
                    dd = float(np.hypot(xp - xg, yp - yg))
                    s["d"].append(dd)
                    if dd < 7:
                        s["tp"] += 1
                    else:
                        s["fp"] += 1
                elif pin:
                    s["fp"] += 1
                elif gin:
                    s["fn"] += 1
                else:
                    s["tn"] += 1
        if (k + 1) % 10 == 0:
            print(f"  ...{k + 1}/{len(data)} gambar ({(time.perf_counter() - t0) / (k + 1):.1f} s/gambar)", flush=True)

    print("\n" + "=" * 70)
    print(f"AKURASI 14 TITIK LAPANGAN ({len(data)} gambar, split {args.split}, benar kalau < 7 px)")
    print("=" * 70)
    print(f"{'varian':24s} {'precision':>10s} {'accuracy':>10s} {'median px':>10s}")
    for v, s in stats.items():
        prec = s["tp"] / (s["tp"] + s["fp"]) if s["tp"] + s["fp"] else 0
        acc = (s["tp"] + s["tn"]) / max(1, s["tp"] + s["tn"] + s["fp"] + s["fn"])
        med = statistics.median(s["d"]) if s["d"] else float("nan")
        print(f"{v:24s} {prec:10.3f} {acc:10.3f} {med:10.2f}")
    print("\nPembanding di README TennisCourtDetector (refine + homography): precision 0.963, accuracy 0.961, median 1.83")


def main():
    ap = argparse.ArgumentParser(description="Tes deteksi lapangan otomatis (TennisCourtDetector)")
    ap.add_argument("input", nargs="?", help="gambar / folder gambar / video (mode 1)")
    ap.add_argument("--dataset", help="folder dataset court (isi images/ + data_val.json) (mode 2)")
    ap.add_argument("--split", default="val")
    ap.add_argument("--max-images", type=int, default=50)
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--court-repo", default=str(ROOT.parent / "TennisCourtDetector"))
    ap.add_argument("--court-weights", default=None)
    ap.add_argument("--out", default="court_output")
    args = ap.parse_args()
    if not args.input and not args.dataset:
        ap.error("kasih path gambar/folder/video, atau --dataset")

    cm = CourtModel(args.court_repo, find_weights(args.court_weights))
    if args.dataset:
        run_dataset(cm, args)
    if args.input:
        run_visual(cm, args)


if __name__ == "__main__":
    main()
