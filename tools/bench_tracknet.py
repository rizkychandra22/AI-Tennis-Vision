"""
Benchmark backend TrackNet DI MESIN INI: kecepatan + akurasi (dibandingin label TrackNet).

Kode inference-nya SAMA dengan yang dipakai app (app/vision/tracknet_detector.py), jadi angka di sini
= yang bakal kejadian di server. Hasil akhirnya rekomendasi TRACKNET_BACKEND buat .env.

Backend yang dites:
  torch          PyTorch (default app sekarang)
  openvino       OpenVINO fp32 (hasil harusnya identik torch)
  openvino_int8  OpenVINO INT8 (dibuat otomatis kalau belum ada, kalibrasi pakai klip LAIN)
  openvino_bf16  OpenVINO bf16 (cuma kalau CPU-nya dukung)

Persiapan (sekali):
    pip install openvino nncf "numpy<2"

Cara pakai (dari root project, venv aktif):
    python tools/bench_tracknet.py "C:\\path\\game1\\Clip10"
    python tools/bench_tracknet.py "C:\\path\\game1\\Clip10" --calib "C:\\path\\game1\\Clip1" --frames 60

Opsi:
    --frames 60             jumlah frame yang dites per backend
    --backends ...          default: torch,openvino,openvino_int8,openvino_bf16
    --calib PATH            klip buat kalibrasi INT8 (default: klip lain di folder game yang sama)
    --rebuild-int8          bikin ulang model INT8 walaupun file-nya sudah ada
    --tol 7                 toleransi benar (pixel)
"""
import argparse
import os
import platform
import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
os.chdir(ROOT)

from app.core.config import settings  # noqa: E402
from app.vision import tracknet_detector as TD  # noqa: E402
from eval_tracknet import load_labels, prf  # noqa: E402


def cpu_info():
    info = {"os": platform.platform(), "cpu_count": os.cpu_count(), "cpu": platform.processor()}
    try:
        import openvino as ov
        core = ov.Core()
        info["cpu"] = core.get_property("CPU", "FULL_DEVICE_NAME")
        info["ov_caps"] = core.get_property("CPU", "OPTIMIZATION_CAPABILITIES")
    except Exception:
        info["ov_caps"] = None
    try:
        import torch
        info["torch_threads"] = torch.get_num_threads()
    except Exception:
        pass
    return info


def calib_inputs(clip_dir: Path, n: int = 40):
    files = sorted(f for f in clip_dir.iterdir() if f.suffix.lower() in (".jpg", ".png"))
    if len(files) < 3:
        sys.exit(f"Klip kalibrasi kekecilan: {clip_dir}")
    idxs = sorted(set(np.linspace(2, len(files) - 1, num=min(n, len(files) - 2)).astype(int).tolist()))
    out = []
    for i in idxs:
        fr = [cv2.resize(cv2.imread(str(files[j])), (TD.IN_W, TD.IN_H)) for j in (i, i - 1, i - 2)]
        x = np.expand_dims(np.rollaxis(np.concatenate(fr, axis=2).astype(np.float32) / 255.0, 2, 0), 0)
        out.append(np.ascontiguousarray(x))
    return out


def pick_calib_clip(eval_clip: Path) -> Path:
    for d in sorted(eval_clip.parent.iterdir()):
        if d.is_dir() and d.resolve() != eval_clip.resolve() and any(d.glob("*.jpg")):
            return d
    sys.exit("Nggak nemu klip lain buat kalibrasi INT8. Kasih manual pakai --calib")


def run_backend(name, frames, rows, args):
    backend, prec = {"openvino_bf16": ("openvino", "bf16")}.get(name, (name, "f32"))
    t0 = time.perf_counter()
    det = TD.TrackNetBallDetector(settings.TRACKNET_WEIGHTS, settings.TORCH_DEVICE, backend=backend,
                                  int8_path=settings.TRACKNET_INT8_MODEL, ov_precision=prec)
    load_s = time.perf_counter() - t0
    run = det._run
    infer_t = []

    def timed(inp):
        s = time.perf_counter()
        out = run(inp)
        infer_t.append(time.perf_counter() - s)
        return out

    det._run = timed
    preds = []
    t0 = time.perf_counter()
    for i, fr in enumerate(frames):
        r = det.detect(fr)
        preds.append(None if r is None else (r[0], r[1]))
        if (i + 1) % 20 == 0:
            print(f"    ...{i + 1}/{len(frames)} frame", flush=True)
    total_s = time.perf_counter() - t0

    tp = fp = fn = 0
    errs = []
    for p, r in zip(preds, rows):
        gt = r["x"] is not None
        if p is not None and gt:
            d = float(np.hypot(p[0] - r["x"], p[1] - r["y"]))
            if d <= args.tol:
                tp += 1
                errs.append(d)
            else:
                fp += 1
        elif p is not None:
            fp += 1
        elif gt:
            fn += 1
    P, R, F1 = prf(tp, fp, fn)
    return {
        "name": name, "load_s": load_s, "preds": preds,
        "infer_ms": 1000 * statistics.mean(infer_t) if infer_t else None,
        "fps": len(frames) / total_s if total_s > 0 else 0.0,
        "P": P, "R": R, "F1": F1, "err": statistics.median(errs) if errs else None,
    }


def agreement(a, b, px=2.0):
    same = 0
    for p, q in zip(a, b):
        if p is None and q is None:
            same += 1
        elif p is not None and q is not None and np.hypot(p[0] - q[0], p[1] - q[1]) <= px:
            same += 1
    return same / max(1, len(a))


def main():
    ap = argparse.ArgumentParser(description="Benchmark backend TrackNet (kecepatan + akurasi)")
    ap.add_argument("clip", help="folder 1 klip TrackNet (jpg + Label.csv) buat dites")
    ap.add_argument("--frames", type=int, default=60)
    ap.add_argument("--backends", default="torch,openvino,openvino_int8,openvino_bf16")
    ap.add_argument("--calib", default=None)
    ap.add_argument("--rebuild-int8", action="store_true")
    ap.add_argument("--tol", type=float, default=7.0)
    args = ap.parse_args()

    info = cpu_info()
    print(f"CPU: {info.get('cpu')} | {info.get('cpu_count')} thread | torch threads: {info.get('torch_threads')}")
    print(f"Kemampuan OpenVINO CPU: {info.get('ov_caps')}")

    clip = Path(args.clip)
    rows = load_labels(clip)[:args.frames]
    frames = [cv2.imread(str(clip / r["file"])) for r in rows]
    if any(f is None for f in frames):
        sys.exit("Ada frame yang nggak kebaca")
    print(f"Klip uji: {clip.parent.name}/{clip.name}, {len(frames)} frame\n")

    names = [b.strip() for b in args.backends.split(",") if b.strip()]
    caps = info.get("ov_caps") or []
    if "openvino_bf16" in names and "BF16" not in caps:
        print("openvino_bf16 dilewati: CPU ini nggak dukung BF16\n")
        names.remove("openvino_bf16")

    if "openvino_int8" in names and (args.rebuild_int8 or not os.path.exists(settings.TRACKNET_INT8_MODEL)):
        calib = Path(args.calib) if args.calib else pick_calib_clip(clip)
        print(f"Bikin model INT8 (kalibrasi pakai {calib.name}, bukan klip uji)... bisa beberapa menit")
        t0 = time.perf_counter()
        try:
            TD.build_openvino_int8(settings.TRACKNET_WEIGHTS, calib_inputs(calib), settings.TRACKNET_INT8_MODEL)
            print(f"  INT8 jadi dalam {time.perf_counter() - t0:.0f} s -> {settings.TRACKNET_INT8_MODEL}\n")
        except Exception as e:
            print(f"  Gagal bikin INT8 ({type(e).__name__}: {e}). Backend ini dilewati.\n")
            names.remove("openvino_int8")

    results = []
    for n in names:
        print(f"[{n}]")
        try:
            results.append(run_backend(n, frames, rows, args))
        except Exception as e:
            print(f"  GAGAL: {type(e).__name__}: {e}")
    if not results:
        sys.exit("Nggak ada backend yang jalan.")

    base = next((r for r in results if r["name"] == "torch"), results[0])
    print("\n" + "=" * 92)
    print(f"HASIL ({len(frames)} frame, toleransi {args.tol:g} px) | baseline: {base['name']}")
    print("=" * 92)
    print(f"{'backend':16s} {'infer ms':>9s} {'fps total':>10s} {'speedup':>8s} {'P':>7s} {'R':>7s} {'F1':>7s} "
          f"{'err px':>7s} {'sama dgn ' + base['name']:>14s}")
    for r in results:
        sp = base["infer_ms"] / r["infer_ms"] if r["infer_ms"] else 0
        r["speedup"], r["agree"] = sp, agreement(r["preds"], base["preds"])
        print(f"{r['name']:16s} {r['infer_ms']:9.0f} {r['fps']:10.2f} {sp:7.2f}x {r['P'] * 100:6.1f}% "
              f"{r['R'] * 100:6.1f}% {r['F1'] * 100:6.1f}% {('%.1f' % r['err']) if r['err'] is not None else '-':>7s} "
              f"{r['agree'] * 100:13.1f}%")

    ok = [r for r in results if r["F1"] >= base["F1"] - 0.01 and r["agree"] >= 0.95]
    best = max(ok, key=lambda r: r["speedup"]) if ok else base
    backend, prec = {"openvino_bf16": ("openvino", "bf16")}.get(best["name"], (best["name"], "f32"))
    print("\nRekomendasi (paling cepat yang F1-nya turun <= 1 poin & >= 95% sama dengan baseline):")
    print(f"  {best['name']}  ({best['speedup']:.2f}x lebih cepat dari {base['name']})")
    print("Tambahkan ke file .env di root project lalu restart server:")
    print(f"  TRACKNET_BACKEND={backend}")
    if backend == "openvino":
        print(f"  OPENVINO_PRECISION={prec}")
    print("\nIngat: klip uji ini juga data latih TrackNet, jadi F1 absolutnya terlalu bagus;"
          " yang penting PERBANDINGAN antar backend.")


if __name__ == "__main__":
    main()
