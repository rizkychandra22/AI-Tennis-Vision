"""
Cek pipeline VIDEO (app/services/video_service.py) end-to-end pakai klip TrackNet berlabel.

Langkahnya:
  1. Frame klip TrackNet (jpg) digabung jadi video .mp4 30 fps (nama file <uuid>.mp4, kayak upload asli)
  2. Video diproses pakai video_service.process_video() -- kode yang sama dengan POST /analysis/analyze
  3. Bounce hasil pipeline dibandingin sama label (status 2 = bounce, 1 = pukulan), toleransi +-2 frame

Nggak butuh server jalan. Hasil JSON-nya juga kesimpan di data/results/ kayak upload biasa.

Cara pakai (dari root project, venv aktif):
    python tools/check_video_service.py "C:\\path\\ke\\game1\\Clip10"
    python tools/check_video_service.py "C:\\path\\ke\\game1\\Clip10" --detector yolo --bounce repo
    python tools/check_video_service.py "C:\\path\\ke\\game1\\Clip10" --max-frames 60     (tes cepat)

--detector / --bounce cuma override setting buat run ini (default: dari config / .env).
Ingat: TrackNet di CPU +-0.3 fps -> klip 109 frame +-6 menit.
"""
import argparse
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)  # path relatif di config (models/, data/) dihitung dari root project

from app.core.config import settings  # noqa: E402


def load_labels(clip_dir: Path):
    sys.path.insert(0, str(ROOT / "tools"))
    from eval_tracknet import load_labels as _ll  # pakai parser yang sama dengan eval_tracknet.py
    return _ll(clip_dir)


def clip_to_video(clip_dir: Path, rows, out_path: Path, max_frames: int, fps: float = 30.0) -> int:
    n = len(rows) if not max_frames else min(len(rows), max_frames)
    first = cv2.imread(str(clip_dir / rows[0]["file"]))
    if first is None:
        sys.exit(f"Frame pertama nggak kebaca: {clip_dir / rows[0]['file']}")
    h, w = first.shape[:2]
    vw = cv2.VideoWriter(str(out_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for i in range(n):
        img = cv2.imread(str(clip_dir / rows[i]["file"]))
        vw.write(img if img is not None else first * 0)
    vw.release()
    return n


def match(pred, gt, tol):
    gt_left, tp, fp = sorted(gt), 0, []
    for p in sorted(pred):
        best = min(gt_left, key=lambda g: abs(g - p), default=None)
        if best is not None and abs(best - p) <= tol:
            tp += 1
            gt_left.remove(best)
        else:
            fp.append(p)
    return tp, fp, gt_left


def main():
    ap = argparse.ArgumentParser(description="Cek video_service.process_video pakai klip TrackNet berlabel")
    ap.add_argument("clip", help="folder 1 klip TrackNet (isi .jpg + Label.csv)")
    ap.add_argument("--detector", choices=["tracknet", "yolo"])
    ap.add_argument("--bounce", choices=["catboost", "repo"])
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--bounce-tol", type=int, default=2)
    ap.add_argument("--corners", help='calibration_corners JSON, misal "[[x,y],[x,y],[x,y],[x,y]]"')
    args = ap.parse_args()

    if args.detector:
        settings.VIDEO_DETECTOR = args.detector
    if args.bounce:
        settings.VIDEO_BOUNCE = args.bounce

    clip = Path(args.clip)
    rows = load_labels(clip)
    tmp = Path(tempfile.gettempdir()) / f"{uuid.uuid4()}.mp4"
    n = clip_to_video(clip, rows, tmp, args.max_frames)
    print(f"Klip {clip.parent.name}/{clip.name}: {n} frame -> {tmp}")
    print(f"Setting: VIDEO_DETECTOR={settings.VIDEO_DETECTOR}, VIDEO_BOUNCE={settings.VIDEO_BOUNCE}")

    corners = [tuple(p) for p in json.loads(args.corners)] if args.corners else None

    from app.services.video_service import video_service  # import di sini biar override setting kepakai
    try:
        res = video_service.process_video(str(tmp), custom_corners=corners)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass

    rows = rows[:n]
    gt_b = [i for i, r in enumerate(rows) if r["status"] == 2]
    gt_hit = [i for i, r in enumerate(rows) if r["status"] == 1]
    pred_b = [b.frame_idx for b in res.bounces]
    tp, fp, fn = match(pred_b, gt_b, args.bounce_tol)
    fp_hit = sum(1 for p in fp if any(abs(p - h) <= args.bounce_tol for h in gt_hit))
    gt_ball = sum(1 for r in rows if r["x"] is not None)

    print("\n" + "=" * 60)
    print("HASIL video_service.process_video")
    print("=" * 60)
    pl = res.pipeline or {}
    print(f"detector={pl.get('detector')}  bounce={pl.get('bounce_method')}  device={pl.get('device')}  "
          f"kalibrasi={pl.get('calibration')}")
    if pl.get("court"):
        print(f"lapangan: {pl['court']}")
    print(f"waktu proses: {pl.get('processing_seconds')} s ({pl.get('processing_fps')} fps)")
    print(f"frame ada bola: {pl.get('frames_with_ball')} (label: {gt_ball})")
    print(f"bounce: {tp}/{len(gt_b)} benar, {len(fp)} salah ({fp_hit} di momen pukulan), {len(fn)} kelewat")
    print(f"  frame bounce pipeline: {pred_b}")
    print(f"  frame bounce label   : {gt_b}")
    print(f"speed per bounce: {[b.speed_kmh for b in res.bounces]}")
    print(f"summary: {res.summary.model_dump()}")
    print(f"video_id: {res.video_id} (filename {res.filename})")
    for w in pl.get("warnings", []):
        print(f"  PERINGATAN: {w}")
    print(f"\nJSON lengkap: {Path(settings.RESULTS_DIR).resolve() / (res.video_id + '.json')}")


if __name__ == "__main__":
    main()
