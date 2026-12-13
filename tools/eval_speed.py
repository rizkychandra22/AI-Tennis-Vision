"""
Evaluasi speed rata-rata pukulan -> mantul di dataset TrackNet (jalur upload).

PENTING: dataset TrackNet NGGAK punya speed asli. Jadi script ini nggak bisa bilang "akurasi speed X%".
Yang diukur:
  1. ORACLE  = metode speed yang sama, tapi pukulan, mantul & posisi bola diambil dari LABEL.
               Ini angka terbaik yang bisa dicapai metodenya kalau deteksi sempurna.
  2. PIPELINE = TrackNet -> CatBoost pukulan + CatBoost mantul -> speed (sama persis dengan app).
  3. Selisih PIPELINE vs ORACLE per mantul -> berapa besar error yang ditambah deteksi.
  4. Cakupan: dari mantul yang punya speed ORACLE, berapa yang dapat speed di PIPELINE.
  5. Titik awal kaki pemain vs titik awal posisi bola (diproyeksikan) -> seberapa beda kalau pakai bola.
  6. Sebaran speed (median, p90, maks) buat cek masuk akal atau nggak.

Kalibrasi lapangan per klip pakai CourtDetector di beberapa frame, aturan terima/tolak sama dengan app.
Deteksi orang (YOLO) cuma dijalanin di frame pukulan, di setiap ukuran --person-imgsz.
Urutan coba kandidat pukulan (--hit-order): `score` (skor model tertinggi dulu, yang dipakai app) dan `newest`
(paling baru dulu, aturan lama). Dua-duanya dihitung sekali jalan; hasil YOLO per frame dipakai ulang.

Cara pakai (dari folder project, venv aktif):
    python tools/eval_speed.py "C:\\path\\ke\\TrackNet" --split test
    python tools/eval_speed.py "C:\\path\\ke\\TrackNet" --split test --track-csv eval_output\\frames_tracknet.csv

Opsi:
    --track-csv PATH       pakai posisi bola dari eval_tracknet.py (--tracker none) biar nggak jalanin TrackNet lagi
    --person-imgsz 640       ukuran gambar YOLO orang (bisa dibandingin: 640,1280)
    --hit-order score,newest urutan coba kandidat pukulan yang dibandingin
    --hit-model / --hit-threshold        default dari .env (VIDEO_HIT_MODEL / VIDEO_HIT_THRESHOLD)
    --bounce-model / --bounce-threshold  default models/ctb_bounce_split_train.cbm @ 0.35 (bukan model bocor)
    --games, --split, --max-clips        filter klip (sama dengan eval_tracknet.py)
    --out eval_output/speed

Output:
    <out>/summary.json   angka ringkasan per ukuran YOLO
    <out>/pairs.csv      detail per mantul (oracle vs pipeline)
"""
import argparse
import csv
import hashlib
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from app.core.config import settings  # noqa: E402
from app.vision.court import CourtModel  # noqa: E402
from app.vision.hit_speed import (ball_window, choose_hit, feet_point, hit_candidates,  # noqa: E402
                                  rank_by_score, speed_for_pair)
from eval_tracknet import find_clips, load_labels  # noqa: E402

HIT_OK_FRAMES = 3  # pukulan pipeline dianggap "pukulan yang sama" kalau selisihnya <= ini


def sha_prefix(path):
    p = Path(path)
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def pct(values, q):
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def rnd(v, n=1):
    return None if v is None else round(v, n)


# --------------------------------------------------------------------------- #
# Kalibrasi lapangan dari gambar (aturan sama dengan VideoService._auto_calibrate)
# --------------------------------------------------------------------------- #
def calibrate_clip(clip, rows, det, samples):
    idxs = sorted(set(np.linspace(0, len(rows) - 1, num=max(1, samples)).astype(int).tolist()))
    corners_all = []
    for i in idxs:
        img = cv2.imread(str(clip / rows[i]["file"]))
        if img is None:
            continue
        res = det.detect(img)
        if res is not None:
            corners_all.append(res["corners"])
    info = {"frames_tried": len(idxs), "frames_ok": len(corners_all), "jitter_px": None}
    if len(corners_all) < max(2, (len(idxs) + 1) // 2):
        return None, info
    arr = np.array(corners_all, dtype=np.float64)
    med = np.median(arr, axis=0)
    info["jitter_px"] = round(float(np.mean(np.linalg.norm(arr - med, axis=2))), 2)
    if info["jitter_px"] > settings.VIDEO_COURT_MAX_JITTER_PX:
        return None, info
    return [(float(x), float(y)) for x, y in med], info


# --------------------------------------------------------------------------- #
# Posisi bola
# --------------------------------------------------------------------------- #
def load_track_csv(path):
    tracks = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = (r["game"], r["clip"])
            if r["pred_x"] not in ("", "None") and r["pred_y"] not in ("", "None"):
                tracks.setdefault(key, {})[int(r["frame"])] = (float(r["pred_x"]), float(r["pred_y"]))
            else:
                tracks.setdefault(key, {})
    return tracks


def run_tracknet(clip, rows, det):
    if hasattr(det, "reset"):
        det.reset()
    track = []
    for i, r in enumerate(rows):
        img = cv2.imread(str(clip / r["file"]))
        pred = det.detect(img) if img is not None else None
        track.append(None if pred is None else (float(pred[0]), float(pred[1])))
        if (i + 1) % 100 == 0:
            print(f"    ...{i + 1}/{len(rows)} frame", flush=True)
    return track


# --------------------------------------------------------------------------- #
# Speed (fungsi yang sama dengan app/services/video_service.py)
# --------------------------------------------------------------------------- #
def compute_speeds(track, hit_frames, bounce_px, court, persons_at, fps, with_ball_start=False, hit_scores=None):
    """Return dict bounce_frame -> {hit, speed, reason, side, speed_ballstart}.
    hit_scores: skor model per frame pukulan (pipeline). Tanpa skor (ORACLE) -> pukulan paling baru dulu."""
    cands = hit_candidates(hit_frames, bounce_px.keys(), fps,
                           settings.VIDEO_HIT_MIN_FLIGHT_S, settings.VIDEO_HIT_MAX_FLIGHT_S)
    vmin, vmax = settings.VIDEO_SPEED_MIN_KMH, settings.VIDEO_SPEED_MAX_KMH
    out = {}
    for b in sorted(bounce_px):
        rec = {"hit": None, "speed": None, "reason": "nggak_ada_pasangan_pukulan", "side": None,
               "speed_ballstart": None}
        hs = cands.get(b)
        if hs:
            chosen = choose_hit(rank_by_score(hs, hit_scores or {}), persons_at, lambda f: ball_window(track, f))
            h = chosen[0] if chosen else hs[0]
            rec["hit"] = h
            if track[h] is not None:
                rec["side"] = "jauh" if court.pixel_to_court(*track[h])[0] < 0 else "dekat"
                if with_ball_start:
                    rec["speed_ballstart"] = speed_for_pair(court.pixel_to_court, track[h], bounce_px[b], b - h,
                                                            fps, vmin, vmax)[0]
            if chosen is None:
                rec["reason"] = "nggak_ada_pemain"
            else:
                rec["speed"], rec["reason"] = speed_for_pair(court.pixel_to_court, feet_point(chosen[1]),
                                                             bounce_px[b], b - h, fps, vmin, vmax)
        out[b] = rec
    return out


def match_bounces(oracle_frames, pipe_frames, tol):
    """Greedy: tiap mantul label -> mantul pipeline terdekat (<= tol frame). Return dict label -> pipe."""
    left = sorted(pipe_frames)
    out = {}
    for g in sorted(oracle_frames):
        best = min(left, key=lambda p: abs(p - g), default=None)
        if best is not None and abs(best - g) <= tol:
            out[g] = best
            left.remove(best)
    return out


# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser(description="Evaluasi speed rata-rata pukulan -> mantul di dataset TrackNet")
    ap.add_argument("data", help="folder root dataset TrackNet (atau folder game / klip)")
    ap.add_argument("--games", default=None)
    ap.add_argument("--split", default="test", choices=["train", "validation", "test", "all"])
    ap.add_argument("--max-clips", type=int, default=0)
    ap.add_argument("--fps", type=float, default=30.0, help="fps dataset TrackNet = 30")
    ap.add_argument("--track-csv", default=None, help="frames_tracknet.csv dari eval_tracknet.py --tracker none")
    ap.add_argument("--tracknet-backend", default=settings.TRACKNET_BACKEND)
    ap.add_argument("--hit-model", default=settings.VIDEO_HIT_MODEL)
    ap.add_argument("--hit-threshold", type=float, default=settings.VIDEO_HIT_THRESHOLD)
    ap.add_argument("--bounce-model", default="models/ctb_bounce_split_train.cbm")
    ap.add_argument("--bounce-threshold", type=float, default=0.35)
    ap.add_argument("--bounce-tol", type=int, default=2)
    ap.add_argument("--person-imgsz", default="640")
    ap.add_argument("--hit-order", default="score,newest")
    ap.add_argument("--court-samples", type=int, default=settings.VIDEO_COURT_SAMPLES)
    ap.add_argument("--out", default="eval_output/speed")
    args = ap.parse_args()

    imgszs = [int(s) for s in args.person_imgsz.split(",") if s.strip()]
    orders = [o.strip() for o in args.hit_order.split(",") if o.strip()]
    if not orders or any(o not in ("score", "newest") for o in orders):
        sys.exit("--hit-order cuma boleh: score, newest")
    variants = [(s, o) for s in imgszs for o in orders]
    for p in (args.hit_model, args.bounce_model):
        if not Path(p).is_file():
            sys.exit(f"Model nggak ada: {p}\n  Latih dulu: python tools/train_bounce_catboost.py <dataset> --event "
                     f"{'hit' if p == args.hit_model else 'bounce'} --tune-threshold")

    clips = find_clips(args.data)
    if not clips:
        sys.exit(f"Nggak ada Label.csv di bawah {args.data}")
    games = {g.strip() for g in args.games.split(",")} if args.games else None
    if args.split != "all":
        split_file = ROOT / "datasets" / "prepared" / "tracknet_splits.json"
        if not split_file.exists():
            sys.exit(f"{split_file} nggak ada; pakai --split all --games game2,game5")
        mapping = json.loads(split_file.read_text(encoding="utf-8"))["group_to_split"]
        sel = {g for g, sp in mapping.items() if sp == args.split}
        games = sel if games is None else games & sel
    if games is not None:
        clips = [c for c in clips if c.parent.name in games]
    if args.max_clips:
        clips = clips[:args.max_clips]
    if not clips:
        sys.exit("Nggak ada klip yang cocok sama filter")
    print(f"{len(clips)} klip ({args.split})")

    from app.vision.bounce_catboost import CatBoostBounceDetector
    from app.vision.court_detector import CourtDetector
    from app.vision.hit_speed import PersonDetector

    hit_det = CatBoostBounceDetector(args.hit_model, threshold=args.hit_threshold)
    bounce_det = CatBoostBounceDetector(args.bounce_model, threshold=args.bounce_threshold)
    court_det = CourtDetector(settings.COURT_WEIGHTS, settings.TORCH_DEVICE, refine=settings.VIDEO_COURT_REFINE)
    persons = {s: PersonDetector(settings.MODELS_DIR, settings.YOLO_MODEL_NAME, settings.VIDEO_PERSON_CONF, s)
               for s in imgszs}
    tracks_csv = load_track_csv(args.track_csv) if args.track_csv else None
    ball_det = None
    if tracks_csv is None:
        from app.vision.tracknet_detector import TrackNetBallDetector
        ball_det = TrackNetBallDetector(settings.TRACKNET_WEIGHTS, settings.TORCH_DEVICE,
                                        backend=args.tracknet_backend, int8_path=settings.TRACKNET_INT8_MODEL,
                                        ov_precision=settings.OPENVINO_PRECISION)
        print(f"TrackNet backend: {ball_det.backend} ({ball_det.device})")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stats = {(s, o): {"rows": [], "reasons_oracle": Counter(), "reasons_pipe": Counter(),
                 "side_total": Counter(), "side_found": Counter()} for s, o in variants}
    court_fail, t0 = [], time.perf_counter()

    for clip in clips:
        cname = f"{clip.parent.name}/{clip.name}"
        rows = load_labels(clip)
        corners, cinfo = calibrate_clip(clip, rows, court_det, args.court_samples)
        if corners is None:
            print(f"[{cname}] lapangan GAGAL ({cinfo}) -> klip dilewati")
            court_fail.append({"clip": cname, **cinfo})
            continue
        court = CourtModel()
        court.set_homography_from_corners(corners)

        if tracks_csv is not None:
            pos = tracks_csv.get((clip.parent.name, clip.name))
            if pos is None:
                sys.exit(f"{cname} nggak ada di {args.track_csv}; jalanin eval_tracknet.py di klip yang sama")
            track = [pos.get(i) for i in range(len(rows))]
        else:
            print(f"[{cname}] TrackNet {len(rows)} frame...", flush=True)
            track = run_tracknet(clip, rows, ball_det)

        label_track = [(r["x"], r["y"]) if r["x"] is not None else None for r in rows]
        gt_hits = [i for i, r in enumerate(rows) if r["status"] == 1]
        gt_bounce = {i: label_track[i] for i, r in enumerate(rows) if r["status"] == 2 and label_track[i]}
        pipe_scored = hit_det.detect_scored(track)
        pipe_hits = [h[0] for h in pipe_scored]
        pipe_scores = {h[0]: h[3] for h in pipe_scored}
        pipe_bounce = {f: (x, y) for f, x, y in bounce_det.detect(track)}
        matched = match_bounces(gt_bounce, pipe_bounce, args.bounce_tol)

        cache = {}

        for s in imgszs:
            def persons_at(frame, s=s):
                if (s, frame) not in cache:
                    img = cv2.imread(str(clip / rows[frame]["file"]))
                    cache[(s, frame)] = persons[s].detect(img) if img is not None else []
                return cache[(s, frame)]

            orc = compute_speeds(label_track, gt_hits, gt_bounce, court, persons_at, args.fps, with_ball_start=True)
            for order in orders:
                pip = compute_speeds(track, pipe_hits, pipe_bounce, court, persons_at, args.fps,
                                     hit_scores=pipe_scores if order == "score" else None)
                add_rows(stats[(s, order)], s, order, cname, orc, pip, matched)
        n_or = sum(1 for r in stats[variants[0]]["rows"] if r["clip"] == cname and r["oracle_speed"] is not None)
        print(f"[{cname}] mantul label {len(gt_bounce)}, pipeline {len(pipe_bounce)}, "
              f"pukulan pipeline {len(pipe_hits)}, speed oracle ({imgszs[0]}) {n_or}", flush=True)
    finish(args, clips, court_fail, t0, stats, variants, out)


def add_rows(st, s, order, cname, orc, pip, matched):
    """Tambah baris per mantul (label & mantul pipeline yang nggak ada di label) ke statistik satu varian."""
    for g, o in orc.items():
        st["reasons_oracle"][o["reason"]] += 1
        if o["hit"] is not None and o["side"]:
            st["side_total"][o["side"]] += 1
            if o["reason"] != "nggak_ada_pemain":
                st["side_found"][o["side"]] += 1
        p_frame = matched.get(g)
        p = pip.get(p_frame) if p_frame is not None else None
        diff = (p["speed"] - o["speed"]) if p and p["speed"] is not None and o["speed"] is not None else None
        st["rows"].append({
            "imgsz": s, "hit_order": order, "clip": cname, "label_bounce": g, "oracle_hit": o["hit"],
            "oracle_speed": o["speed"],
            "oracle_reason": o["reason"], "oracle_speed_ballstart": o["speed_ballstart"],
            "pipe_bounce": p_frame, "pipe_hit": p["hit"] if p else None,
            "pipe_speed": p["speed"] if p else None, "pipe_reason": p["reason"] if p else "mantul_nggak_kedeteksi",
            "hit_same": (p is not None and p["hit"] is not None and o["hit"] is not None
                         and abs(p["hit"] - o["hit"]) <= HIT_OK_FRAMES),
            "diff_kmh": rnd(diff), "false_bounce": False})
    for pf, p in pip.items():
        st["reasons_pipe"][p["reason"]] += 1
        if pf not in matched.values():
            st["rows"].append({
                "imgsz": s, "hit_order": order, "clip": cname, "label_bounce": None, "oracle_hit": None,
                "oracle_speed": None,
                "oracle_reason": None, "oracle_speed_ballstart": None, "pipe_bounce": pf,
                "pipe_hit": p["hit"], "pipe_speed": p["speed"], "pipe_reason": p["reason"],
                "hit_same": False, "diff_kmh": None, "false_bounce": True})


def finish(args, clips, court_fail, t0, stats, variants, out):
    summary = {
        "split": args.split, "clips": len(clips), "clips_court_failed": court_fail, "fps": args.fps,
        "elapsed_s": round(time.perf_counter() - t0, 1),
        "settings": {
            "hit_model": args.hit_model, "hit_model_sha256": sha_prefix(args.hit_model),
            "hit_threshold": args.hit_threshold,
            "bounce_model": args.bounce_model, "bounce_model_sha256": sha_prefix(args.bounce_model),
            "bounce_threshold": args.bounce_threshold, "bounce_tol": args.bounce_tol,
            "flight_s": [settings.VIDEO_HIT_MIN_FLIGHT_S, settings.VIDEO_HIT_MAX_FLIGHT_S],
            "speed_kmh_range": [settings.VIDEO_SPEED_MIN_KMH, settings.VIDEO_SPEED_MAX_KMH],
            "person_conf": settings.VIDEO_PERSON_CONF, "track_source": args.track_csv or "tracknet",
        },
        "by_variant": {},
    }
    for s, order in variants:
        st = stats[(s, order)]
        rows = st["rows"]
        real = [r for r in rows if not r["false_bounce"]]
        orc_ok = [r for r in real if r["oracle_speed"] is not None]
        both = [r for r in orc_ok if r["pipe_speed"] is not None]
        diffs = [abs(r["diff_kmh"]) for r in both]
        pdiffs = [abs(r["diff_kmh"]) / r["oracle_speed"] * 100 for r in both]
        fb = [r for r in rows if r["false_bounce"] and r["pipe_speed"] is not None]
        pipe_no_oracle = [r for r in real if r["pipe_speed"] is not None and r["oracle_speed"] is None]
        fb_ball = [abs(r["oracle_speed_ballstart"] - r["oracle_speed"]) for r in orc_ok
                   if r["oracle_speed_ballstart"] is not None]
        pipe_speeds = [r["pipe_speed"] for r in rows if r["pipe_speed"] is not None]
        orc_speeds = [r["oracle_speed"] for r in orc_ok]
        summary["by_variant"][f"{s}/{order}"] = {
            "imgsz": s, "hit_order": order,
            "label_bounces": len(real),
            "oracle_with_speed": len(orc_ok),
            "oracle_reasons": dict(st["reasons_oracle"]),
            "oracle_player_found_by_side": {k: f"{st['side_found'][k]}/{v}" for k, v in st["side_total"].items()},
            "pipeline_bounces": sum(st["reasons_pipe"].values()),
            "pipeline_with_speed": len(pipe_speeds),
            "pipeline_reasons": dict(st["reasons_pipe"]),
            "coverage_vs_oracle": f"{len(both)}/{len(orc_ok)}",
            "coverage_pct": rnd(len(both) / len(orc_ok) * 100 if orc_ok else None),
            "same_hit_pct": rnd(sum(r["hit_same"] for r in both) / len(both) * 100 if both else None),
            "abs_diff_kmh": {"median": rnd(statistics.median(diffs) if diffs else None), "p90": rnd(pct(diffs, .9))},
            "abs_diff_pct": {"median": rnd(statistics.median(pdiffs) if pdiffs else None),
                             "p90": rnd(pct(pdiffs, .9)),
                             "within_10pct": sum(1 for d in pdiffs if d <= 10),
                             "over_25pct": sum(1 for d in pdiffs if d > 25)},
            "speed_on_false_bounce": len(fb),
            "speed_where_oracle_null": len(pipe_no_oracle),
            "feet_vs_ballstart_abs_diff_kmh": {"n": len(fb_ball),
                                               "median": rnd(statistics.median(fb_ball) if fb_ball else None),
                                               "p90": rnd(pct(fb_ball, .9))},
            "oracle_speed_kmh": {"median": rnd(statistics.median(orc_speeds) if orc_speeds else None),
                                 "p10": rnd(pct(orc_speeds, .1)), "p90": rnd(pct(orc_speeds, .9)),
                                 "max": rnd(max(orc_speeds) if orc_speeds else None)},
            "pipeline_speed_kmh": {"median": rnd(statistics.median(pipe_speeds) if pipe_speeds else None),
                                   "p10": rnd(pct(pipe_speeds, .1)), "p90": rnd(pct(pipe_speeds, .9)),
                                   "max": rnd(max(pipe_speeds) if pipe_speeds else None)},
        }

    with open(out / "pairs.csv", "w", newline="", encoding="utf-8") as f:
        fields = ["imgsz", "hit_order", "clip", "label_bounce", "oracle_hit", "oracle_speed", "oracle_reason",
                  "oracle_speed_ballstart", "pipe_bounce", "pipe_hit", "pipe_speed", "pipe_reason", "hit_same",
                  "diff_kmh", "false_bounce"]
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for v in variants:
            w.writerows(stats[v]["rows"])
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\n=== Ringkasan (nggak ada speed asli di dataset; ORACLE = metode sama, input dari label) ===")
    print(f"Lapangan gagal: {len(court_fail)}/{len(clips)} klip")
    for m in summary["by_variant"].values():
        print(f"\n[YOLO orang imgsz {m['imgsz']} | urutan pukulan: {m['hit_order']}]")
        print(f"  speed ORACLE      : {m['oracle_with_speed']}/{m['label_bounces']} mantul label "
              f"| pemain ketemu per sisi {m['oracle_player_found_by_side']}")
        print(f"  alasan null ORACLE: {m['oracle_reasons']}")
        print(f"  speed PIPELINE    : {m['pipeline_with_speed']}/{m['pipeline_bounces']} mantul terdeteksi "
              f"| alasan {m['pipeline_reasons']}")
        print(f"  cakupan vs ORACLE : {m['coverage_vs_oracle']} ({m['coverage_pct']}%), pukulan sama "
              f"{m['same_hit_pct']}%")
        print(f"  selisih           : median {m['abs_diff_kmh']['median']} km/j "
              f"({m['abs_diff_pct']['median']}%), p90 {m['abs_diff_pct']['p90']}% "
              f"| <=10%: {m['abs_diff_pct']['within_10pct']}, >25%: {m['abs_diff_pct']['over_25pct']}")
        print(f"  speed di mantul palsu: {m['speed_on_false_bounce']} | speed padahal ORACLE null: "
              f"{m['speed_where_oracle_null']}")
        print(f"  kaki vs bola (ORACLE): median beda {m['feet_vs_ballstart_abs_diff_kmh']['median']} km/j, "
              f"p90 {m['feet_vs_ballstart_abs_diff_kmh']['p90']} (n={m['feet_vs_ballstart_abs_diff_kmh']['n']})")
        print(f"  sebaran ORACLE    : {m['oracle_speed_kmh']}")
        print(f"  sebaran PIPELINE  : {m['pipeline_speed_kmh']}")
    print(f"\nTersimpan: {out / 'summary.json'}, {out / 'pairs.csv'}")


if __name__ == "__main__":
    main()
