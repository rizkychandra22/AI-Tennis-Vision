"""Jalankan pipeline upload (video_service.process_video) ke video apa saja, lalu tampilkan hasilnya.

Beda dengan check_video_service.py (butuh klip TrackNet berlabel), script ini buat video bebas,
misalnya rekaman HP. Nggak ada label, jadi hasilnya dicek pakai mata lewat overlay.

Cara pakai (dari root project, venv aktif):
    python tools/run_video.py "C:\\path\\rally.mp4"
    python tools/run_video.py "C:\\path\\rally.mp4" --overlay
    python tools/run_video.py "C:\\path\\rally.mp4" --overlay --corners "[[x,y],[x,y],[x,y],[x,y]]"
    python tools/run_video.py "C:\\path\\rally.mp4" --detector yolo --bounce repo
    python tools/run_video.py "%USERPROFILE%\\Downloads\\WhatsApp Video*.mp4" --overlay
        (pakai * -> dipilih file cocok yang paling baru di-download)

Output:
    ringkasan di layar + JSON hasil di data/results/ (sama seperti upload biasa)
    --overlay : debug_output/<nama>_overlay.mp4 (bola, jejak, lapangan, bounce)
                + debug_output/<nama>_bounce<N>.png di frame tiap bounce

Override (--detector, --bounce, --no-court-auto, --backend) cuma berlaku buat run ini.
Video & output jangan di-commit (sudah di-ignore).
"""
import argparse
import glob
import json
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)  # path relatif di config (models/, data/) dihitung dari root project

from app.core.config import settings  # noqa: E402


def fmt(v, unit="", nd=1):
    return "-" if v is None else f"{v:.{nd}f}{unit}"


def draw_overlay(video_path, res, out_dir: Path, stem: str, trail=12):
    """Video overlay + PNG per bounce. Posisi bola diambil dari trajectory_sample (semua deteksi)."""
    pts = {p.frame_idx: (p.pixel.x, p.pixel.y) for p in res.trajectory_sample}
    bounces = {b.frame_idx: b for b in res.bounces}
    court = (res.pipeline or {}).get("court") or {}
    corners = court.get("corners")
    calib = (res.pipeline or {}).get("calibration")

    cap = cv2.VideoCapture(str(video_path))
    cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)
    fps = cap.get(cv2.CAP_PROP_FPS) or res.fps or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    out_dir.mkdir(parents=True, exist_ok=True)
    out_mp4 = out_dir / f"{stem}_overlay.mp4"
    writer = cv2.VideoWriter(str(out_mp4), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    pngs = []
    shown = []  # bounce yang sudah lewat (tetap digambar)
    try:
        i = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if corners:
                color = (0, 200, 255) if calib == "default_perspective" else (0, 255, 0)
                poly = [tuple(int(round(c)) for c in p) for p in corners]
                for a, b in zip(poly, poly[1:] + poly[:1]):
                    cv2.line(frame, a, b, color, 2)
            recent = [pts[j] for j in range(max(0, i - trail), i + 1) if j in pts]
            for a, b in zip(recent, recent[1:]):
                cv2.line(frame, (int(a[0]), int(a[1])), (int(b[0]), int(b[1])), (255, 200, 0), 2)
            if i in pts:
                cv2.circle(frame, (int(pts[i][0]), int(pts[i][1])), 8, (0, 255, 255), 2)
            if i in bounces:
                shown.append(bounces[i])
            for b in shown:
                x, y = int(b.pixel_coord.x), int(b.pixel_coord.y)
                if b.is_in is None:
                    col, tag = (200, 200, 200), "?"
                else:
                    col, tag = ((0, 220, 0), "IN") if b.is_in else ((0, 0, 255), "OUT")
                cv2.drawMarker(frame, (x, y), col, cv2.MARKER_CROSS, 18, 2)
                label = f"#{b.bounce_index} {tag} {fmt(b.speed_kmh, ' km/j')}"
                cv2.putText(frame, label, (x + 10, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, 2)
            cv2.putText(frame, f"frame {i}  {i / fps:.2f}s  kalibrasi: {calib}", (12, 28),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            writer.write(frame)
            if i in bounces:
                png = out_dir / f"{stem}_bounce{bounces[i].bounce_index}.png"
                cv2.imwrite(str(png), frame)
                pngs.append(png)
            i += 1
    finally:
        cap.release()
        writer.release()
    return out_mp4, pngs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", help="file video (mp4/mov/avi/...)")
    ap.add_argument("--detector", choices=["tracknet", "yolo"])
    ap.add_argument("--bounce", choices=["catboost", "repo"])
    ap.add_argument("--backend", choices=["torch", "openvino", "openvino_int8"], help="TRACKNET_BACKEND")
    ap.add_argument("--corners", help='calibration_corners JSON, misal "[[x,y],[x,y],[x,y],[x,y]]"')
    ap.add_argument("--no-court-auto", action="store_true", help="matikan deteksi court otomatis")
    ap.add_argument("--game-mode", choices=["singles", "doubles"], help="garis samping IN/OUT (default dari setting)")
    ap.add_argument("--overlay", action="store_true", help="bikin video overlay + PNG tiap bounce")
    ap.add_argument("--out", default="debug_output")
    args = ap.parse_args()

    video_arg = os.path.expandvars(args.video)
    if any(ch in video_arg for ch in "*?"):
        matches = [m for m in glob.glob(video_arg) if os.path.isfile(m)]
        if not matches:
            sys.exit(f"Belum ada file yang cocok dengan: {video_arg}\n"
                     f"Download dulu videonya (misal dari WhatsApp), lalu jalankan lagi.")
        video_arg = max(matches, key=os.path.getmtime)
        print(f"Pakai file paling baru: {video_arg}")
    src = Path(video_arg)
    if not src.is_file():
        sys.exit(f"Video nggak ketemu: {src}")
    if args.detector:
        settings.VIDEO_DETECTOR = args.detector
    if args.bounce:
        settings.VIDEO_BOUNCE = args.bounce
    if args.backend:
        settings.TRACKNET_BACKEND = args.backend
    if args.no_court_auto:
        settings.VIDEO_COURT_AUTO = False
    settings.VIDEO_TRAJECTORY_SAMPLE_MAX = 10 ** 9  # semua deteksi, biar overlay lengkap
    corners = None
    if args.corners:
        corners = [tuple(map(float, p)) for p in json.loads(args.corners)]
        if len(corners) != 4:
            sys.exit("--corners harus 4 titik")

    from app.services.video_service import video_service  # setelah override setting

    # Salin ke nama <uuid><ext> seperti upload asli (video_id = uuid), file asli nggak disentuh.
    tmp = Path(tempfile.mkdtemp())
    work = tmp / f"{uuid.uuid4()}{src.suffix.lower()}"
    shutil.copy2(src, work)
    try:
        res = video_service.process_video(str(work), custom_corners=corners, original_filename=src.name,
                                          game_mode=args.game_mode)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    p = res.pipeline or {}
    bar = "=" * 78
    print(f"\n{bar}\n{src.name}: {res.total_frames} frame, {res.fps:.2f} fps, {res.duration_seconds:.2f} s\n{bar}")
    print(f"detector      : {p.get('detector')} ({p.get('tracknet_backend') or '-'}, {p.get('device') or '-'})")
    print(f"bounce        : {p.get('bounce_method')} | mode {p.get('game_mode')}")
    court = p.get("court") or {}
    extra = ""
    if court.get("frames_tried"):
        extra = (f" | court ok {court.get('frames_ok')}/{court.get('frames_tried')} frame, "
                 f"jitter {fmt(court.get('jitter_px'), ' px')}, reproj {fmt(court.get('reproj_err_px'), ' px')}")
    print(f"kalibrasi     : {p.get('calibration')}{extra}")
    if court.get("corners"):
        print(f"pojok singles : {json.dumps([[round(x, 1), round(y, 1)] for x, y in court['corners']])}")
    print(f"bola terdeteksi: {p.get('frames_with_ball')}/{res.total_frames} frame")
    print(f"waktu proses  : {fmt(p.get('processing_seconds'), ' s')} ({fmt(p.get('processing_fps'), ' fps')}, "
          f"{fmt(p.get('processing_to_video_ratio'), 'x durasi video')})")
    if p.get("timings_s"):
        print("per tahap     : " + ", ".join(f"{k} {v:.1f}s" for k, v in p["timings_s"].items()))
    s = res.summary
    io_txt = "IN/OUT tidak diketahui" if s.in_count is None else f"IN {s.in_count} / OUT {s.out_count}"
    print(f"ringkasan     : {s.total_bounces} bounce, {io_txt}, "
          f"max {fmt(s.max_speed_kmh, ' km/j')}, rata2 {fmt(s.avg_speed_kmh, ' km/j')}")
    if res.bounces:
        print(f"\n{'#':>2s} {'frame':>5s} {'detik':>6s} {'pixel (x,y)':>14s} {'court (m)':>16s} {'IN/OUT':>6s} "
              f"{'jarak garis':>11s} {'speed':>10s}")
        for b in res.bounces:
            cc = f"({b.court_coord.x:.2f},{b.court_coord.y:.2f})" if b.court_coord else "-"
            io = "-" if b.is_in is None else ("IN" if b.is_in else "OUT")
            print(f"{b.bounce_index:2d} {b.frame_idx:5d} {b.timestamp:6.2f} "
                  f"{f'({b.pixel_coord.x:.0f},{b.pixel_coord.y:.0f})':>14s} {cc:>16s} {io:>6s} "
                  f"{fmt(b.distance_to_line_cm, ' cm', 0):>11s} {fmt(b.speed_kmh, ' km/j'):>10s}")
    if p.get("warnings"):
        print("\nperingatan:")
        for w_ in p["warnings"]:
            print(f"  - {w_}")
    print(f"\nJSON: {Path(settings.RESULTS_DIR) / (res.video_id + '.json')}")

    if args.overlay:
        out_mp4, pngs = draw_overlay(src, res, Path(args.out), src.stem)
        print(f"Overlay: {out_mp4}")
        for png in pngs:
            print(f"         {png}")


if __name__ == "__main__":
    main()
