"""Kecepatan rata-rata pukulan -> mantul (jalur upload).

Kecepatan = jarak di lapangan dari titik pukul ke titik mantul / waktu terbang.

Titik pukul TIDAK pakai posisi bola (bola lagi di udara 1-3 m, homography cuma valid buat titik di tanah,
proyeksinya bisa meleset beberapa meter), tapi pakai posisi KAKI pemain yang mukul (bawah-tengah kotak
deteksi orang), yang pasti ada di tanah.

Penjaga supaya angka nggak ngarang (gagal salah satu -> speed null):
1. pukulan dipasangkan ke mantul cuma kalau waktu terbangnya masuk akal dan nggak ada mantul lain di antaranya
   (mantul kedua sebelum dipukul balik = null, bukan speed yang dihitung dari pukulan sebelum mantul pertama);
2. harus ada pemain di dekat bola waktu pukulan. Kandidat dicoba dari skor model pukulan TERTINGGI (model sering
   "nembak" lagi beberapa frame setelah pukulan asli; skor tertinggi lebih dekat ke pukulan asli, dipilih di game4 /
   validation, lihat tasks/report/04). Kandidat tanpa pemain di dekat bola (pukulan palsu) dilewati;
3. bola harus nyebrang net (kaki pemain & titik mantul beda sisi);
4. hasil di dalam VIDEO_SPEED_MIN_KMH..VIDEO_SPEED_MAX_KMH.

Fungsi di sini dipakai video_service DAN tools/eval_speed.py, jadi angka evaluasi = angka app.
"""
import math
import os
from functools import lru_cache
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

Box = Tuple[float, float, float, float]  # x1, y1, x2, y2 (piksel)
Pt = Tuple[float, float]
PERSON_CLASS = 0  # COCO "person"
HIT_WINDOW = 2    # frame pukulan hasil deteksi bisa meleset +-2 frame -> cek posisi bola di jendela ini


def hit_candidates(hit_frames: Iterable[int], bounce_frames: Iterable[int], fps: float,
                   min_flight_s: float, max_flight_s: float) -> Dict[int, List[int]]:
    """Untuk tiap mantul: pukulan yang terjadi setelah mantul sebelumnya, dengan waktu terbang
    min_flight_s..max_flight_s, urut dari yang PALING BARU. Mantul tanpa kandidat nggak masuk hasil (null)."""
    hits = sorted(set(int(h) for h in hit_frames))
    bounces = sorted(set(int(b) for b in bounce_frames))
    out: Dict[int, List[int]] = {}
    prev_bounce = -1
    for b in bounces:
        cands = [h for h in hits if prev_bounce < h < b and min_flight_s <= (b - h) / fps <= max_flight_s]
        if cands:
            out[b] = sorted(cands, reverse=True)
        prev_bounce = b
    return out


def rank_by_score(candidates: Sequence[int], scores: Mapping[int, float]) -> List[int]:
    """Urutkan kandidat pukulan dari skor model tertinggi; skor sama / nggak ada -> yang paling baru dulu."""
    return sorted(candidates, key=lambda h: (-scores.get(h, 0.0), -h))


def choose_hit(candidates: Sequence[int], persons_at: Callable[[int], Sequence[Box]],
               ball_at: Callable[[int], Sequence[Pt]]) -> Optional[Tuple[int, Box]]:
    """Kandidat pertama (sesuai urutan) yang ada pemain di dekat bolanya. None = nggak ada satu pun."""
    for h in candidates:
        box = pick_hitter(persons_at(h), ball_at(h))
        if box is not None:
            return h, box
    return None


def ball_window(track: Sequence[Optional[Pt]], frame: int, half: int = HIT_WINDOW) -> List[Pt]:
    """Posisi bola yang terdeteksi di frame-half .. frame+half."""
    lo, hi = max(0, frame - half), min(len(track) - 1, frame + half)
    return [track[i] for i in range(lo, hi + 1) if track[i] is not None]


def pick_hitter(boxes: Sequence[Box], ball_pts: Sequence[Pt], reach: float = 0.8, top: float = 0.8,
                bottom: float = 0.2) -> Optional[Box]:
    """Pemain yang mukul = kotak orang yang, setelah diperbesar seukuran jangkauan raket, memuat bola di salah
    satu frame sekitar pukulan. Perbesaran dihitung dari TINGGI kotak (lebih stabil dari lebar):
    samping `reach`*tinggi, atas `top`*tinggi, bawah `bottom`*tinggi.
    Lebih dari satu kandidat -> yang pusatnya paling dekat ke bola. None = nggak ada pemain di dekat bola."""
    best, best_d = None, math.inf
    for box in boxes:
        x1, y1, x2, y2 = box
        h = y2 - y1
        if h <= 0 or x2 <= x1:
            continue
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        for bx, by in ball_pts:
            if x1 - reach * h <= bx <= x2 + reach * h and y1 - top * h <= by <= y2 + bottom * h:
                d = math.hypot(bx - cx, by - cy) / h
                if d < best_d:
                    best, best_d = box, d
    return best


def feet_point(box: Box) -> Pt:
    """Titik kaki = bawah-tengah kotak orang (di tanah)."""
    x1, _, x2, y2 = box
    return (x1 + x2) / 2, y2


def avg_speed_kmh(start_court: Pt, end_court: Pt, n_frames: int, fps: float) -> Optional[float]:
    """Jarak di lapangan (meter) / waktu (detik), dalam km/jam. None kalau waktunya nol."""
    if n_frames <= 0 or fps <= 0:
        return None
    dist_m = math.hypot(end_court[0] - start_court[0], end_court[1] - start_court[1])
    return dist_m / (n_frames / fps) * 3.6


def speed_for_pair(to_court: Callable[[float, float], Pt], start_px: Pt, bounce_px: Pt, n_frames: int,
                   fps: float, vmin: float, vmax: float) -> Tuple[Optional[float], str]:
    """Speed rata-rata dari titik awal (piksel, di tanah) ke titik mantul. Return (km/jam | None, alasan).
    Koordinat lapangan: net di x = 0, jadi bola yang sah harus pindah tanda x."""
    start, end = to_court(*start_px), to_court(*bounce_px)
    if start[0] * end[0] >= 0:
        return None, "nggak_nyebrang_net"
    v = avg_speed_kmh(start, end, n_frames, fps)
    if v is None:
        return None, "waktu_nol"
    if not vmin <= v <= vmax:
        return None, "di_luar_rentang"
    return round(v, 1), "ok"


@lru_cache(maxsize=2)
def _load_yolo(model_ref: str):
    from ultralytics import YOLO  # import di sini: berat & opsional
    return YOLO(model_ref)


class PersonDetector:
    """Deteksi orang (COCO kelas 0) pakai YOLO yang sama dengan BallDetector."""

    def __init__(self, models_dir: str, model_name: str, conf: float = 0.3, imgsz: int = 640):
        local = os.path.join(models_dir, model_name)
        self.model_ref = local if os.path.exists(local) else model_name  # ultralytics download kalau belum ada
        self.conf = conf
        self.imgsz = imgsz
        self.model = _load_yolo(self.model_ref)

    def detect(self, frame) -> List[Box]:
        res = self.model.predict(frame, classes=[PERSON_CLASS], conf=self.conf, imgsz=self.imgsz,
                                 verbose=False)[0]
        return [tuple(float(v) for v in b) for b in res.boxes.xyxy.tolist()]
