"""
Tahap 0 - Debug: kenapa bola nggak kedeteksi di video?

Script ini NGGAK ngubah kode app. Dia cuma manggil detector yang sama
(app/vision/ball_detector.py) lalu ngebandingin beberapa variasi:

  1. Detector repo apa adanya (YOLO imgsz default 640 + fallback warna HSV)
  2. YOLO yang sama tapi imgsz 1280
  3. YOLO semua kelas (biar kelihatan YOLO "ngelihat" apa aja di frame)
  4. Mask warna HSV sebelum & sesudah MORPH_OPEN 5x5

Cara pakai (dari folder project, venv aktif):
    python tools/debug_detect.py "C:\\path\\ke\\video.mp4"

Opsi:
    --samples 6        jumlah frame yang disimpan jadi gambar panel
    --stride 2         ringkasan full-video: cek tiap N frame (1 = semua frame)
    --out debug_output folder output

Output:
    debug_output/frame_XXXX.jpg  -> panel 2x2 per frame sampel
    debug_output/summary.txt     -> ringkasan angka + interpretasi
"""
import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import settings  # noqa: E402
from app.vision.ball_detector import BallDetector  # noqa: E402

# Parameter warna SAMA PERSIS dengan BallDetector._color_detect
HSV_LOWER = np.array([28, 80, 80])
HSV_UPPER = np.array([65, 255, 255])
OPEN_KERNEL = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
AREA_MIN, AREA_MAX, CIRC_MIN = 15, 2000, 0.45
COCO_SPORTS_BALL = 32
PANEL_W = 640


# --------------------------------------------------------------------------- #
# Analisis per frame
# --------------------------------------------------------------------------- #
def yolo_boxes(model, frame, imgsz, conf, classes=None):
    """Return list of (name, conf, x1, y1, x2, y2)."""
    if model is None:
        return []
    kwargs = dict(source=frame, conf=conf, imgsz=imgsz, verbose=False)
    if classes is not None:
        kwargs["classes"] = classes
    res = model.predict(**kwargs)
    out = []
    if len(res) and res[0].boxes is not None and len(res[0].boxes):
        names = res[0].names
        for box, c, cls in zip(res[0].boxes.xyxy.cpu().numpy(),
                               res[0].boxes.conf.cpu().numpy(),
                               res[0].boxes.cls.cpu().numpy()):
            out.append((names[int(cls)], float(c), *[float(v) for v in box]))
    return out


def hsv_analysis(frame):
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    raw = cv2.inRange(hsv, HSV_LOWER, HSV_UPPER)
    opened = cv2.morphologyEx(raw, cv2.MORPH_OPEN, OPEN_KERNEL)
    total = raw.shape[0] * raw.shape[1]

    def blobs(mask):
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        return cnts

    raw_cnts, open_cnts = blobs(raw), blobs(opened)
    candidates = []
    for cnt in open_cnts:
        area = cv2.contourArea(cnt)
        if AREA_MIN < area < AREA_MAX:
            (cx, cy), r = cv2.minEnclosingCircle(cnt)
            circ = area / (np.pi * r * r) if r > 0 else 0
            if circ > CIRC_MIN:
                candidates.append((cx, cy, r))
    # blob kecil (luas 2-30 px) di mask mentah: kandidat bola kecil yang bisa kehapus MORPH_OPEN
    small_raw = sum(1 for c in raw_cnts if 2 <= cv2.contourArea(c) <= 30)
    largest = max((cv2.contourArea(c) for c in raw_cnts), default=0)
    return {
        "raw": raw, "opened": opened,
        "frac_raw": float(np.count_nonzero(raw)) / total,
        "frac_open": float(np.count_nonzero(opened)) / total,
        "n_raw": len(raw_cnts), "n_open": len(open_cnts),
        "small_raw": small_raw, "largest_raw": largest,
        "candidates": candidates,
    }


# --------------------------------------------------------------------------- #
# Gambar panel
# --------------------------------------------------------------------------- #
def _fit(img):
    h, w = img.shape[:2]
    s = PANEL_W / w
    return cv2.resize(img, (PANEL_W, int(h * s))), s


def _caption(img, text):
    cv2.rectangle(img, (0, 0), (img.shape[1], 26), (0, 0, 0), -1)
    cv2.putText(img, text, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return img


def build_panel(frame, all640, ball1280, repo_res, repo_src, hsv):
    p1, s = _fit(frame.copy())
    for name, c, x1, y1, x2, y2 in all640:
        col = (0, 0, 255) if name == "sports ball" else (0, 200, 0)
        cv2.rectangle(p1, (int(x1 * s), int(y1 * s)), (int(x2 * s), int(y2 * s)), col, 1)
        cv2.putText(p1, f"{name} {c:.2f}", (int(x1 * s), max(30, int(y1 * s) - 3)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, col, 1, cv2.LINE_AA)
    if repo_res:
        cv2.circle(p1, (int(repo_res[0] * s), int(repo_res[1] * s)), 10, (0, 0, 255), 2)
    _caption(p1, f"YOLO@640 semua kelas | hasil repo: {repo_src}")

    p2, s = _fit(frame.copy())
    for _, c, x1, y1, x2, y2 in ball1280:
        cv2.rectangle(p2, (int(x1 * s), int(y1 * s)), (int(x2 * s), int(y2 * s)), (0, 0, 255), 2)
        cv2.putText(p2, f"ball {c:.2f}", (int(x1 * s), max(30, int(y1 * s) - 3)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 255), 1, cv2.LINE_AA)
    _caption(p2, f"YOLO@1280 sports ball (conf>=0.05): {len(ball1280)}")

    p3, _ = _fit(cv2.cvtColor(hsv["raw"], cv2.COLOR_GRAY2BGR))
    _caption(p3, f"Mask HSV mentah: {hsv['frac_raw']*100:.1f}% frame, blob kecil={hsv['small_raw']}")

    p4, s = _fit(cv2.cvtColor(hsv["opened"], cv2.COLOR_GRAY2BGR))
    for cx, cy, r in hsv["candidates"]:
        cv2.circle(p4, (int(cx * s), int(cy * s)), max(6, int(r * s) + 4), (0, 0, 255), 2)
    _caption(p4, f"Setelah MORPH_OPEN 5x5: {hsv['frac_open']*100:.1f}%, kandidat={len(hsv['candidates'])}")

    top, bottom = np.hstack([p1, p2]), np.hstack([p3, p4])
    return np.vstack([top, bottom])


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description="Debug deteksi bola (Tahap 0)")
    ap.add_argument("video")
    ap.add_argument("--samples", type=int, default=6)
    ap.add_argument("--stride", type=int, default=2)
    ap.add_argument("--out", default="debug_output")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        sys.exit(f"Video nggak bisa dibuka: {args.video}")
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"Video: {w}x{h}, {fps:.2f} fps, {n} frame")

    print("Load detector repo (YOLO)...")
    det = BallDetector()
    model = det.model
    if model is None:
        print("!! YOLO gagal di-load, cuma filter warna yang jalan.")
    thr = settings.BALL_CONF_THRESHOLD

    # ---------------- 1. Frame sampel -> gambar panel ----------------
    lo, hi = int(n * 0.05), max(int(n * 0.95) - 1, 0)
    sample_idx = sorted(set(np.linspace(lo, hi, num=max(1, args.samples)).astype(int).tolist()))
    sample_lines = []
    for idx in sample_idx:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            continue
        all640 = yolo_boxes(model, frame, 640, 0.25)
        ball640 = yolo_boxes(model, frame, 640, 0.05, [COCO_SPORTS_BALL])
        ball1280 = yolo_boxes(model, frame, 1280, 0.05, [COCO_SPORTS_BALL])
        hsv = hsv_analysis(frame)
        repo_res = det.detect(frame)  # panggilan ASLI ke kode repo
        if repo_res is None:
            repo_src = "TIDAK KETEMU"
        elif any(c >= thr for _, c, *_ in ball640):
            repo_src = f"YOLO conf {repo_res[2]:.2f}"
        else:
            repo_src = "HSV (fallback warna)"
        panel = build_panel(frame, all640, ball1280, repo_res, repo_src, hsv)
        cv2.imwrite(str(out / f"frame_{idx:04d}.jpg"), panel)

        seen = {}
        for name, *_ in all640:
            seen[name] = seen.get(name, 0) + 1
        best640 = max((c for _, c, *_ in ball640), default=0.0)
        best1280 = max((c for _, c, *_ in ball1280), default=0.0)
        line = (f"frame {idx:4d} | repo: {repo_src:20s} | ball conf max @640={best640:.2f} @1280={best1280:.2f} "
                f"| HSV mentah {hsv['frac_raw']*100:5.1f}% kandidat={len(hsv['candidates'])} "
                f"blob-kecil={hsv['small_raw']} | YOLO lihat: {seen or '-'}")
        sample_lines.append(line)
        print(line)

    # ---------------- 2. Ringkasan full video ----------------
    print(f"\nRingkasan full video (tiap {args.stride} frame)...")
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    stats = dict(checked=0, repo=0, repo_yolo=0, repo_hsv=0, y640=0, y1280=0, hsv=0)
    frac_sum, t640, t1280 = 0.0, 0.0, 0.0
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % args.stride == 0:
            stats["checked"] += 1
            t0 = time.perf_counter()
            b640 = yolo_boxes(model, frame, 640, thr, [COCO_SPORTS_BALL])
            t1 = time.perf_counter()
            b1280 = yolo_boxes(model, frame, 1280, thr, [COCO_SPORTS_BALL])
            t2 = time.perf_counter()
            t640 += t1 - t0
            t1280 += t2 - t1
            hsv = hsv_analysis(frame)
            frac_sum += hsv["frac_raw"]
            has_hsv = len(hsv["candidates"]) > 0
            stats["y640"] += bool(b640)
            stats["y1280"] += bool(b1280)
            stats["hsv"] += has_hsv
            # logika repo: YOLO dulu, kalau kosong baru HSV
            if b640:
                stats["repo"] += 1
                stats["repo_yolo"] += 1
            elif has_hsv:
                stats["repo"] += 1
                stats["repo_hsv"] += 1
            if stats["checked"] % 25 == 0:
                print(f"  ...{idx}/{n}")
        idx += 1
    cap.release()

    c = max(stats["checked"], 1)
    pct = lambda k: f"{stats[k]:4d} / {stats['checked']} ({stats[k] / c * 100:5.1f}%)"  # noqa: E731
    avg_frac = frac_sum / c * 100
    summary = [
        f"Video: {args.video}",
        f"Resolusi {w}x{h}, {fps:.2f} fps, {n} frame. Dicek tiap {args.stride} frame -> {stats['checked']} frame.",
        "",
        "Frame yang ada 'bola' (conf >= %.2f):" % thr,
        f"  Detector repo (total)     : {pct('repo')}",
        f"    - dari YOLO@640         : {pct('repo_yolo')}",
        f"    - dari fallback HSV     : {pct('repo_hsv')}",
        f"  YOLO@640 saja             : {pct('y640')}",
        f"  YOLO@1280                 : {pct('y1280')}",
        f"  Kandidat HSV              : {pct('hsv')}",
        f"  Rata-rata mask HSV mentah : {avg_frac:.1f}% luas frame",
        f"  Waktu YOLO per frame      : 640 = {t640 / c * 1000:.0f} ms, 1280 = {t1280 / c * 1000:.0f} ms",
        "",
        "Interpretasi otomatis:",
    ]
    notes = []
    if stats["y1280"] > stats["y640"] * 1.5 and stats["y1280"] - stats["y640"] >= 3:
        notes.append("- Resolusi berpengaruh: YOLO@1280 nemu jauh lebih banyak dari @640. Repo pakai default 640.")
    if stats["y640"] == 0 and stats["y1280"] == 0:
        notes.append("- YOLO COCO nggak nemu bola sama sekali di dua resolusi -> perlu model khusus bola tenis "
                     "(TrackNet / YOLO fine-tune).")
    if avg_frac > 5:
        notes.append(f"- Mask warna nutup {avg_frac:.0f}% frame (lapangan/latar ikut kuning-hijau) -> fallback HSV "
                     "nggak bisa diandalkan di video ini.")
    if stats["repo_hsv"] > stats["repo_yolo"]:
        notes.append("- Mayoritas 'deteksi' repo datang dari fallback HSV, bukan YOLO -> cek panel, rawan salah objek.")
    if not notes:
        notes.append("- Nggak ada pola mencolok. Lihat gambar panel di folder output.")
    summary += notes + ["", "Detail frame sampel:"] + sample_lines

    text = "\n".join(summary)
    (out / "summary.txt").write_text(text, encoding="utf-8")
    print("\n" + text)
    print(f"\nGambar panel & summary.txt ada di: {out.resolve()}")


if __name__ == "__main__":
    main()
