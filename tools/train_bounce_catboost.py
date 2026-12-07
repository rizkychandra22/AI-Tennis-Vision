"""Latih ulang model bounce CatBoost HANYA pakai game split `train`, lalu nilai di `validation` & `test`.

Kenapa: ctb_regr_bounce.cbm pretrained (yastrebksv) dilatih pakai SEMUA game TrackNet dengan
train_test_split acak per baris (bounce_train.py), jadi game2/game5 ikut ke-training. Angka 110/112
di laporan 02 bocor. Script ini bikin model yang belum pernah lihat game validation/test.

Yang SAMA dengan training asli (bounce_train.py): fitur (lag 1..2 maju/mundur: selisih x/y + rasionya,
12 kolom), target (status == 2), CatBoostRegressor RMSE, grid hyperparameter. Yang BEDA:
  - data training cuma game split `train` (datasets/prepared/tracknet_splits.json)
  - frame visibility 0 dianggap posisi kosong (nggak ikut jadi fitur)
  - seed tetap (--seed) biar bisa diulang
Model pretrained NGGAK ditimpa. Model baru default ke models/ctb_bounce_split_train.cbm.

--event hit: cara yang sama (fitur, grid, split), tapi targetnya momen PUKULAN (status 1), buat
kecepatan rata-rata pukulan -> mantul. Model ke models/ctb_hit_split_train.cbm, laporan ke
eval_output/catboost_hit.json. Nggak ada model pretrained pembanding buat pukulan.

Penilaian pakai CatBoostBounceDetector dari app (smoothing + threshold 0.45, sama persis dengan
jalur upload) dan metrik event yang sama dengan eval_tracknet.py (+-2 frame):
  ORACLE   : posisi bola dari label
  TrackNet : posisi dari eval_output/frames_tracknet.csv hasil eval_tracknet.py (kalau ada),
             jadi TrackNet nggak perlu dijalankan ulang.
Kedua model (pretrained & baru) dinilai di data yang sama, jadi bisa langsung dibandingin.

Data: cukup file Label.csv. Bisa langsung dari Dataset.zip (nggak perlu extract) atau folder hasil extract.

Contoh:
    python tools/train_bounce_catboost.py "C:\\Users\\nama\\Downloads\\Dataset.zip"
    python tools/train_bounce_catboost.py "C:\\path\\TrackNet" --tracknet-frames eval_output\\frames_tracknet.csv
    python tools/train_bounce_catboost.py "C:\\Downloads\\Dataset" "C:\\Downloads\\game1"   (game kepisah di 2 folder)
    python tools/train_bounce_catboost.py "C:\\path\\Dataset.zip" --tune-threshold

--tune-threshold: threshold model baru (0,05-0,70) dipilih dari F1 terbaik di game VALIDATION (posisi label), lalu
dipakai apa adanya di game test. Game test nggak ikut milih apa-apa, jadi angkanya tetap jujur.

Butuh: pip install catboost (sudah ada di requirements). Tanpa GPU, beberapa menit di CPU.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
import time
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from app.vision.bounce_catboost import DEFAULT_COLS, NUM_LAGS, CatBoostBounceDetector, load_catboost  # noqa: E402
from eval_tracknet import match_events, prf  # noqa: E402  (pencocokan sama persis dengan eval)

SPLITS_FILE = ROOT / "datasets" / "prepared" / "tracknet_splits.json"
LABEL_RE = re.compile(r"(game\d+)[/\\](clip\d+)[/\\]label\.csv$", re.IGNORECASE)
# event -> (status target, status "lawan" buat ngitung salah-deteksi, nama, nama lawan)
EVENTS = {"bounce": (2, 1, "bounce", "pukulan"), "hit": (1, 2, "pukulan", "bounce")}
TARGET_STATUS, OTHER_STATUS = 2, 1  # diset di main() sesuai --event

GRID = {  # sama dengan bounce_train.py
    "iterations": [150, 200, 250],
    "learning_rate": [0.03, 0.1],
    "depth": [2, 4, 6],
    "l2_leaf_reg": [0.2, 0.5, 1, 3],
}


# --------------------------------------------------------------------------- #
# Baca label
# --------------------------------------------------------------------------- #
def _num(v):
    try:
        f = float(v)
        return None if f != f else f
    except (TypeError, ValueError):
        return None


def parse_label_csv(text):
    reader = csv.DictReader(io.StringIO(text))
    cols = {c.strip().lower(): c for c in reader.fieldnames}

    def col(*prefixes):
        for p in prefixes:
            for k in cols:
                if k.startswith(p):
                    return cols[k]
        raise KeyError(f"kolom {prefixes} nggak ada; kolom: {list(cols)}")

    c_vis, c_x, c_y = col("vis"), col("x"), col("y")
    c_status = col("status", "traj")
    rows = []
    for r in reader:
        vis = int(_num(r[c_vis]) or 0)
        x, y = _num(r[c_x]), _num(r[c_y])
        present = vis > 0 and x is not None and y is not None
        rows.append({"vis": vis, "x": x if present else None, "y": y if present else None,
                     "status": int(_num(r[c_status]) or 0)})
    return rows


def load_all_labels(sources):
    """Gabung label dari beberapa sumber (zip/folder). Klip yang sama di 2 sumber -> pakai yang pertama."""
    labels = {}
    for src in sources:
        for k, rows in load_labels_from(src).items():
            if k in labels:
                print(f"  (lewati {k[0]}/{k[1]} dari {src}: sudah ada dari sumber sebelumnya)")
                continue
            labels[k] = rows
    return labels


def load_labels_from(source):
    """Return {(game, clip): rows}. game/clip pakai huruf kecil: ('game1', 'clip3')."""
    source = Path(source)
    labels = {}
    if source.is_file() and source.suffix.lower() == ".zip":
        with zipfile.ZipFile(source) as zf:
            for name in zf.namelist():
                m = LABEL_RE.search(name)
                if m:
                    text = zf.read(name).decode("utf-8-sig")
                    labels[(m.group(1).lower(), m.group(2).lower())] = parse_label_csv(text)
    elif source.is_dir():
        for p in source.rglob("*"):
            if p.name.lower() != "label.csv" or not p.is_file():
                continue
            m = LABEL_RE.search(p.relative_to(source.parent).as_posix())
            if m:
                labels[(m.group(1).lower(), m.group(2).lower())] = parse_label_csv(p.read_text(encoding="utf-8-sig"))
    else:
        sys.exit(f"Sumber data nggak ketemu: {source} (kasih path Dataset.zip atau folder TrackNet)")
    if not labels:
        sys.exit(f"Nggak ada gameX/ClipY/Label.csv di {source}")
    return labels


def clip_sort_key(k):
    return int(re.sub(r"\D", "", k[0])), int(re.sub(r"\D", "", k[1]))


# --------------------------------------------------------------------------- #
# Fitur (sama dengan bounce_train.py / CatBoostBounceDetector, tanpa smoothing)
# --------------------------------------------------------------------------- #
def clip_features(rows):
    xs = [r["x"] for r in rows]
    ys = [r["y"] for r in rows]
    eps = 1e-15
    feats, target = [], []
    n = len(rows)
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
        feats.append([f[c] for c in DEFAULT_COLS])
        target.append(1 if rows[i]["status"] == TARGET_STATUS else 0)
    return feats, target


# --------------------------------------------------------------------------- #
# Posisi TrackNet tersimpan
# --------------------------------------------------------------------------- #
def load_tracknet_tracks(path):
    tracks = defaultdict(dict)
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            x, y = _num(r["pred_x"]), _num(r["pred_y"])
            tracks[(r["game"].lower(), r["clip"].lower())][int(r["frame"])] = (x, y) if x is not None else None
    out = {}
    for k, d in tracks.items():
        n = max(d) + 1
        out[k] = [d.get(i) for i in range(n)]
    return out


# --------------------------------------------------------------------------- #
# Penilaian
# --------------------------------------------------------------------------- #
def evaluate(detector, clips, labels, tracks=None, tol=2):
    tot = defaultdict(int)
    used = 0
    for k in clips:
        rows = labels[k]
        if tracks is None:
            track = [(r["x"], r["y"]) if r["x"] is not None else None for r in rows]
        else:
            track = tracks.get(k)
            if track is None or len(track) != len(rows):
                continue  # klip ini nggak ada / panjangnya beda di CSV TrackNet
        frames = [b[0] for b in detector.detect(track)]
        gt = [i for i, row in enumerate(rows) if row["status"] == TARGET_STATUS]
        others = [i for i, row in enumerate(rows) if row["status"] == OTHER_STATUS]
        tp, fp_list, fn_list = match_events(frames, gt, tol)
        tot["tp"] += tp
        tot["fp"] += len(fp_list)
        tot["fn"] += len(fn_list)
        tot["fp_on_other"] += sum(1 for f in fp_list if any(abs(f - o) <= tol for o in others))
        tot["gt"] += len(gt)
        used += 1
    p, rc, f1 = prf(tot["tp"], tot["fp"], tot["fn"])
    return dict(clips=used, tp=tot["tp"], fp=tot["fp"], fn=tot["fn"], fp_on_other=tot["fp_on_other"],
                gt=tot["gt"], precision=round(p, 4), recall=round(rc, 4), f1=round(f1, 4))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="+",
                    help="Dataset.zip atau folder berisi gameX/ClipY/Label.csv (boleh lebih dari satu)")
    ap.add_argument("--event", default="bounce", choices=list(EVENTS),
                    help="bounce (default) atau hit (momen pukulan)")
    ap.add_argument("--out", default=None,
                    help="path model baru (default models/ctb_<event>_split_train.cbm)")
    ap.add_argument("--pretrained", default=str(ROOT / "models" / "ctb_regr_bounce.cbm"),
                    help="model pembanding (pretrained)")
    ap.add_argument("--tracknet-frames", default=str(ROOT / "eval_output" / "frames_tracknet.csv"),
                    help="frames_tracknet.csv dari eval_tracknet.py; kalau nggak ada, cuma ORACLE")
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--threshold", type=float, default=0.45, help="threshold skor (sama dengan app)")
    ap.add_argument("--tune-threshold", action="store_true",
                    help="pilih threshold model baru dari F1 terbaik di split validation (posisi label)")
    ap.add_argument("--report", default=None,
                    help="default eval_output/catboost_retrain.json (bounce) / catboost_hit.json (hit)")
    args = ap.parse_args()

    global TARGET_STATUS, OTHER_STATUS
    TARGET_STATUS, OTHER_STATUS, ev_name, other_name = EVENTS[args.event]
    if args.out is None:
        args.out = str(ROOT / "models" / f"ctb_{args.event}_split_train.cbm")
    if args.report is None:
        args.report = str(ROOT / "eval_output" / ("catboost_retrain.json" if args.event == "bounce"
                                                  else "catboost_hit.json"))

    try:
        import catboost as ctb
    except ImportError:
        sys.exit("catboost belum ke-install. Jalanin: pip install catboost")

    group_to_split = json.loads(SPLITS_FILE.read_text(encoding="utf-8"))["group_to_split"]
    labels = load_all_labels(args.source)
    by_split = defaultdict(list)
    for k in sorted(labels, key=clip_sort_key):
        split = group_to_split.get(k[0])
        if split:
            by_split[split].append(k)
    games = {s: sorted({k[0] for k in ks}, key=lambda g: int(g[4:])) for s, ks in by_split.items()}
    expected_train = sorted([g for g, s in group_to_split.items() if s == "train"], key=lambda g: int(g[4:]))
    print(f"Label: {len(labels)} klip | train {games.get('train')} | validation {games.get('validation')} "
          f"| test {games.get('test')}")
    if games.get("train") != expected_train:
        missing = sorted(set(expected_train) - set(games.get("train", [])), key=lambda g: int(g[4:]))
        sys.exit(f"Game train belum lengkap, kurang {missing}. Kasih Dataset.zip yang lengkap, "
                 f"atau tambahin folder game yang kurang sebagai sumber berikutnya.")

    # ---------------- training (game train saja) ----------------
    X, y = [], []
    for k in by_split["train"]:
        f, t = clip_features(labels[k])
        X += f
        y += t
    X = np.array(X, dtype=np.float64)
    y = np.array(y, dtype=np.float64)
    if y.sum() == 0:
        sys.exit(f"Nggak ada contoh {ev_name} (status {TARGET_STATUS}) yang punya posisi lengkap di data training.")
    print(f"Training [{args.event}]: {len(X)} baris fitur dari {len(by_split['train'])} klip, {int(y.sum())} {ev_name}. "
          f"Grid {np.prod([len(v) for v in GRID.values()])} kombinasi...")
    t0 = time.time()
    model = ctb.CatBoostRegressor(loss_function="RMSE", random_seed=args.seed, verbose=False,
                                  allow_writing_files=False)
    search = model.grid_search(GRID, X=X, y=y, partition_random_seed=args.seed, train_size=0.8,
                               shuffle=True, refit=True, calc_cv_statistics=False, verbose=False, plot=False,
                               log_cout=io.StringIO())  # log 'bestTest' per kombinasi nggak ditampilkan
    model.set_feature_names(list(DEFAULT_COLS))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    model.save_model(str(out))
    train_s = time.time() - t0
    print(f"Selesai {train_s:.0f} s. Param terbaik: {search['params']}. Model: {out}")

    # ---------------- penilaian ----------------
    tracks = None
    if args.tracknet_frames and Path(args.tracknet_frames).exists():
        tracks = load_tracknet_tracks(args.tracknet_frames)
    else:
        print("frames_tracknet.csv nggak ada -> cuma dinilai pakai posisi label (ORACLE)")

    # ---------------- threshold dari validation (opsional) ----------------
    sweep, tuned = [], None
    if args.tune_threshold:
        val_clips = by_split.get("validation", [])
        if not val_clips:
            sys.exit("--tune-threshold butuh game split validation (game4) di sumber data")
        load_catboost.cache_clear()
        for t in [round(0.05 + 0.05 * i, 2) for i in range(14)]:  # 0.05 .. 0.70
            r = evaluate(CatBoostBounceDetector(str(out), threshold=t), val_clips, labels)
            sweep.append(dict(threshold=t, **r))
        # F1 tertinggi; kalau seri pilih yang paling dekat 0.45 (default app)
        tuned = max(sweep, key=lambda r: (r["f1"], -abs(r["threshold"] - args.threshold)))["threshold"]
        print(f"\nThreshold dari validation ({', '.join(games['validation'])}, posisi label):")
        print(f"  {'thr':>5s} {'P':>7s} {'R':>7s} {'F1':>7s} {'benar/asli':>11s} {'salah':>6s}")
        for r in sweep:
            mark = "  <- dipilih" if r["threshold"] == tuned else ""
            print(f"  {r['threshold']:5.2f} {r['precision'] * 100:6.1f}% {r['recall'] * 100:6.1f}% {r['f1'] * 100:6.1f}% "
                  f"{str(r['tp']) + '/' + str(r['gt']):>11s} {r['fp']:6d}{mark}")

    models = {"split_train": (out, args.threshold)}
    if args.event == "bounce":  # model pretrained cuma ada buat bounce
        models = {"pretrained": (Path(args.pretrained), args.threshold), **models}
    if tuned is not None and tuned != args.threshold:
        models[f"split_train@{tuned:.2f}"] = (out, tuned)
    results = []
    for mname, (mpath, thr) in models.items():
        if not mpath.exists():
            print(f"  (lewati {mname}: {mpath} nggak ada)")
            continue
        load_catboost.cache_clear()
        det = CatBoostBounceDetector(str(mpath), threshold=thr)
        for split in ("validation", "test"):
            clips = by_split.get(split, [])
            if not clips:
                continue
            results.append(dict(model=mname, threshold=thr, split=split, source="ORACLE",
                                **evaluate(det, clips, labels)))
            if tracks is not None:
                r = evaluate(det, clips, labels, tracks)
                if r["clips"]:
                    results.append(dict(model=mname, threshold=thr, split=split, source="TrackNet", **r))

    bar = "=" * 92
    print(f"\n{bar}\n{ev_name.upper()} (+-2 frame) - model dilatih ulang di game train\n{bar}")
    print(f"{'model':17s} {'split':11s} {'sumber':9s} {'klip':>4s} {'P':>7s} {'R':>7s} {'F1':>7s} "
          f"{'benar/asli':>11s} {'salah':>6s} {'@' + other_name:>9s}")
    for r in results:
        print(f"{r['model']:17s} {r['split']:11s} {r['source']:9s} {r['clips']:4d} {r['precision'] * 100:6.1f}% "
              f"{r['recall'] * 100:6.1f}% {r['f1'] * 100:6.1f}% {str(r['tp']) + '/' + str(r['gt']):>11s} "
              f"{r['fp']:6d} {r['fp_on_other']:9d}")
    print("\nCara baca:")
    if args.event == "bounce":
        print("  - pretrained  : model yastrebksv, ikut dilatih pakai game validation & test -> angkanya bocor")
    print(f"  - @{other_name:8s}: {ev_name} palsu yang ternyata momen {other_name}")
    print("  - split_train : model baru, cuma lihat game train -> ini angka yang jujur buat game4/game2/game5")
    if tuned is not None and tuned != args.threshold:
        print(f"  - split_train@{tuned:.2f}: threshold dipilih di validation; angka validation-nya jadi optimistis,"
              " angka test tetap jujur")
    elif tuned is not None:
        print(f"  - threshold terbaik di validation = {tuned:.2f} (sama dengan default), jadi nggak ada baris tambahan")
    print("  - TrackNet    : posisi dari frames_tracknet.csv (TrackNet sendiri tetap bocor, lihat laporan 02)")

    report = dict(
        created_at=time.strftime("%Y-%m-%d %H:%M:%S"),
        source=[str(s) for s in args.source], splits_file=str(SPLITS_FILE.relative_to(ROOT)),
        event=args.event, games=games, train_rows=int(len(X)), train_events=int(y.sum()), seed=args.seed,
        grid=GRID, best_params=search["params"], train_seconds=round(train_s, 1),
        threshold=args.threshold, tuned_threshold=tuned, threshold_sweep_validation=sweep, model_path=str(out), model_sha256=sha256(out),
        pretrained_sha256=sha256(args.pretrained) if Path(args.pretrained).exists() else None,
        tracknet_frames=args.tracknet_frames if tracks is not None else None,
        results=results,
    )
    rep = Path(args.report)
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"\nRingkasan: {rep}")


if __name__ == "__main__":
    main()
