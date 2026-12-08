import logging
import math
import os
import threading
import time
import uuid
from datetime import datetime
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from app.core.config import settings
from app.vision.court import CourtModel
from app.vision.hit_speed import speed_for_pair
from app.vision.ball_detector import BallDetector
from app.vision.bounce_detector import BounceDetector
from app.vision.in_out_classifier import InOutClassifier
from app.schemas.analysis import (
    VideoAnalysisResponse,
    BounceEvent,
    AnalysisSummary,
    Point2D,
    TrajectoryPoint
)
from app.services.analysis_service import analysis_service

logger = logging.getLogger(__name__)

Track = List[Optional[Tuple[float, float]]]
ProgressFn = Callable[[int, int], None]  # (frame_selesai, total_frame)
BounceFn = Callable[[Track, List[Tuple[int, float, float]]], List[Tuple[int, float, float]]]

# Speed sementara (P1): jarak titik bola 1-3 frame sebelum bounce -> titik bounce, di bidang lapangan.
# Titik sebelum bounce masih melayang, jadi proyeksi homography-nya bisa meleset. Definisi final di P4.
SPEED_LOOKBACK_FRAMES = 3


GAME_MODES = ("singles", "doubles")


def resolve_game_mode(game_mode: Optional[str]) -> str:
    """Normalisasi mode permainan. None/"" -> settings.VIDEO_GAME_MODE. Nilai lain -> ValueError."""
    mode = (game_mode or settings.VIDEO_GAME_MODE or "singles").strip().lower()
    if mode not in GAME_MODES:
        raise ValueError(f"game_mode harus salah satu dari {', '.join(GAME_MODES)}, bukan {game_mode!r}")
    return mode


class VideoService:
    """Service to process tennis match videos (mode upload) and produce structured analytics.

    Detector & metode bounce dipilih lewat settings (VIDEO_DETECTOR, VIDEO_BOUNCE).
    Modul yang dipakai mode live (BallDetector, BounceDetector, VisionPipeline) tidak diubah.
    """

    def __init__(self):
        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
        os.makedirs(settings.RESULTS_DIR, exist_ok=True)
        self._yolo_detector: Optional[BallDetector] = None
        # 1 video diproses dalam satu waktu: CPU-bound, dan model (YOLO/TrackNet) dipakai bareng antar thread
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    # Pemilihan komponen
    # ------------------------------------------------------------------ #
    def _get_yolo(self) -> BallDetector:
        if self._yolo_detector is None:  # stateless -> cukup 1 instance
            self._yolo_detector = BallDetector()
        return self._yolo_detector

    def _make_detector(self, warnings: List[str]):
        mode = (settings.VIDEO_DETECTOR or "").lower()
        if mode == "tracknet":
            from app.vision.tracknet_detector import TrackNetBallDetector
            backends = [settings.TRACKNET_BACKEND]
            if (settings.TRACKNET_BACKEND or "torch").lower() != "torch":
                backends.append("torch")  # kalau backend cepat gagal, coba PyTorch dulu sebelum YOLO
            for backend in backends:
                try:
                    det = TrackNetBallDetector(settings.TRACKNET_WEIGHTS, settings.TORCH_DEVICE, backend=backend,
                                               int8_path=settings.TRACKNET_INT8_MODEL,
                                               ov_precision=settings.OPENVINO_PRECISION)
                    return det, "tracknet", det.device
                except Exception as e:  # bobot/backend nggak ada -> jangan diam-diam
                    msg = f"TrackNet backend '{backend}' tidak bisa dipakai ({type(e).__name__}: {e})"
                    warnings.append(msg)
                    logger.warning(msg)
            warnings.append("Fallback ke YOLO COCO (akurasi rendah)")
        elif mode != "yolo":
            warnings.append(f"VIDEO_DETECTOR '{mode}' tidak dikenal; pakai YOLO")
        return self._get_yolo(), "yolo", None

    def _make_bounce(self, warnings: List[str]) -> Tuple[BounceFn, str]:
        mode = (settings.VIDEO_BOUNCE or "").lower()
        if mode == "catboost":
            try:
                from app.vision.bounce_catboost import CatBoostBounceDetector
                det = CatBoostBounceDetector(settings.CATBOOST_BOUNCE_MODEL)
                return (lambda track, raw: det.detect(track)), "catboost"
            except Exception as e:
                msg = f"CatBoost bounce tidak bisa dipakai ({e}); fallback ke BounceDetector repo"
                warnings.append(msg)
                logger.warning(msg)
        elif mode != "repo":
            warnings.append(f"VIDEO_BOUNCE '{mode}' tidak dikenal; pakai BounceDetector repo")
        bd = BounceDetector()
        return (lambda track, raw: bd.detect_in_batch(raw)), "repo"

    # ------------------------------------------------------------------ #
    # Helper
    # ------------------------------------------------------------------ #
    @staticmethod
    def _auto_calibrate(video_path: str, court: CourtModel, warnings: List[str]):
        """Deteksi lapangan otomatis. Return (calibration_name | None, info | None). None = gagal -> pakai tebakan."""
        if not settings.VIDEO_COURT_AUTO:
            return None, None
        try:
            from app.vision.court_detector import CourtDetector, auto_calibrate
            det = CourtDetector(settings.COURT_WEIGHTS, settings.TORCH_DEVICE, refine=settings.VIDEO_COURT_REFINE)
            info = auto_calibrate(video_path, det, settings.VIDEO_COURT_SAMPLES)
        except Exception as e:
            msg = f"Deteksi lapangan otomatis tidak bisa dipakai ({type(e).__name__}: {e})"
            warnings.append(msg)
            logger.warning(msg)
            return None, None
        min_ok = max(2, (info["frames_tried"] + 1) // 2)
        if info["corners"] is None or info["frames_ok"] < min_ok:
            warnings.append(f"Lapangan cuma kedeteksi di {info['frames_ok']}/{info['frames_tried']} frame sampel")
            return None, info
        if info["jitter_px"] is not None and info["jitter_px"] > settings.VIDEO_COURT_MAX_JITTER_PX:
            warnings.append(f"Posisi lapangan antar frame geser {info['jitter_px']} px "
                            f"(batas {settings.VIDEO_COURT_MAX_JITTER_PX}); kamera kemungkinan bergerak")
            return None, info
        court.set_homography_from_corners(info["corners"])
        return "auto_court_detector", info

    @staticmethod
    def _video_id_from_path(video_path: str) -> str:
        stem = os.path.splitext(os.path.basename(video_path))[0]
        try:
            return str(uuid.UUID(stem))  # API menyimpan upload sebagai <uuid>.<ext>
        except ValueError:
            return str(uuid.uuid4())

    @staticmethod
    def _detect_hits(track: Track) -> List[Tuple[int, float, float, float]]:
        """Momen pukulan dari lintasan bola (CatBoost, dilatih di game split train): (frame, x, y, skor)."""
        from app.vision.bounce_catboost import CatBoostBounceDetector
        det = CatBoostBounceDetector(settings.VIDEO_HIT_MODEL, threshold=settings.VIDEO_HIT_THRESHOLD)
        return det.detect_scored(track)

    @staticmethod
    def _make_person_detector():
        from app.vision.hit_speed import PersonDetector
        return PersonDetector(settings.MODELS_DIR, settings.YOLO_MODEL_NAME, settings.VIDEO_PERSON_CONF,
                              settings.VIDEO_PERSON_IMGSZ)

    def _hits_for_bounces(self, cap, track: Track, bounce_frames: List[int], fps: float,
                          warnings: List[str]):
        """Pasangkan tiap mantul dengan pukulan sebelumnya + kaki pemain yang mukul.
        Return (dict bounce_frame -> (hit_frame, (kaki_x, kaki_y)), info) atau (None, info) kalau metode ini
        nggak bisa jalan (model pukulan / deteksi orang nggak ada atau error) -> pemanggil pakai cara lama.
        Error di sini nggak boleh bikin seluruh analisis gagal (IN/OUT tetap harus keluar)."""
        info = {"hits_detected": 0, "hits_paired": 0, "hits_with_player": 0}
        try:
            return self._match_hits(cap, track, bounce_frames, fps, info), info
        except Exception as e:
            msg = (f"Speed rata-rata pukulan->mantul tidak bisa dipakai ({type(e).__name__}: {e}); "
                   f"pakai cara lama (instant_pre_bounce)")
            warnings.append(msg)
            logger.warning(msg)
            return None, {"hits_detected": 0, "hits_paired": 0, "hits_with_player": 0}

    def _match_hits(self, cap, track: Track, bounce_frames: List[int], fps: float, info: Dict[str, int]):
        from app.vision.hit_speed import ball_window, choose_hit, feet_point, hit_candidates, rank_by_score
        hits = self._detect_hits(track)
        persons = self._make_person_detector()
        # (frame, x, y, skor); tanpa skor -> 0 (urutan jadi yang paling baru dulu)
        hit_scores = {int(h[0]): float(h[3]) if len(h) > 3 else 0.0 for h in hits}
        hit_frames = sorted(hit_scores)
        info["hits_detected"] = len(hit_frames)
        cands = hit_candidates(hit_frames, bounce_frames, fps,
                               settings.VIDEO_HIT_MIN_FLIGHT_S, settings.VIDEO_HIT_MAX_FLIGHT_S)
        info["hits_paired"] = len(cands)
        boxes_cache: Dict[int, list] = {}

        def persons_at(f: int) -> list:
            if f not in boxes_cache:
                cap.set(cv2.CAP_PROP_POS_FRAMES, f)
                ok, frame = cap.read()
                boxes_cache[f] = persons.detect(frame) if ok else []
            return boxes_cache[f]

        out = {}
        for b_frame, hs in cands.items():
            chosen = choose_hit(rank_by_score(hs, hit_scores), persons_at, lambda f: ball_window(track, f))
            if chosen is not None:  # nggak ada pemain di dekat bola -> pukulan palsu / nggak yakin -> speed null
                h_frame, box = chosen
                out[b_frame] = (h_frame, feet_point(box))
        info["hits_with_player"] = len(out)
        return out

    @staticmethod
    def _speed_kmh(court: CourtModel, track: Track, b_frame: int, bx: float, by: float,
                   fps: float) -> Optional[float]:
        for back in range(1, SPEED_LOOKBACK_FRAMES + 1):
            j = b_frame - back
            if j < 0:
                break
            if track[j] is not None:
                p1 = court.pixel_to_court(track[j][0], track[j][1])
                p2 = court.pixel_to_court(bx, by)
                dist_m = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
                v = dist_m / (back / fps) * 3.6
                if settings.VIDEO_SPEED_MIN_KMH <= v <= settings.VIDEO_SPEED_MAX_KMH:
                    return round(v, 1)
                return None  # nggak masuk akal -> jujur null
        return None

    @staticmethod
    def _sample_evenly(items: Sequence, max_n: int) -> list:
        if len(items) <= max_n:
            return list(items)
        idx = np.unique(np.linspace(0, len(items) - 1, num=max_n).round().astype(int))
        return [items[i] for i in idx]

    # ------------------------------------------------------------------ #
    # Main
    # ------------------------------------------------------------------ #
    def process_video(
        self,
        video_path: str,
        custom_corners: Optional[List[Tuple[float, float]]] = None,
        progress_cb: Optional[ProgressFn] = None,
        original_filename: Optional[str] = None,
        game_mode: Optional[str] = None,
    ) -> VideoAnalysisResponse:
        """game_mode: 'singles' / 'doubles'; None = settings.VIDEO_GAME_MODE."""
        mode = resolve_game_mode(game_mode)
        with self._lock:
            return self._process_video(video_path, custom_corners, progress_cb, original_filename, mode)

    def _process_video(
        self,
        video_path: str,
        custom_corners: Optional[List[Tuple[float, float]]],
        progress_cb: Optional[ProgressFn],
        original_filename: Optional[str],
        game_mode: str = "singles",
    ) -> VideoAnalysisResponse:
        t_start = time.perf_counter()
        warnings: List[str] = []

        cap = cv2.VideoCapture(video_path)
        try:
            return self._analyze_capture(cap, video_path, custom_corners, progress_cb, original_filename,
                                         t_start, warnings, game_mode)
        finally:
            cap.release()  # dilepas juga kalau gagal di tengah jalan

    def _analyze_capture(
        self,
        cap: "cv2.VideoCapture",
        video_path: str,
        custom_corners: Optional[List[Tuple[float, float]]],
        progress_cb: Optional[ProgressFn],
        original_filename: Optional[str],
        t_start: float,
        warnings: List[str],
        game_mode: str = "singles",
    ) -> VideoAnalysisResponse:
        if not cap.isOpened():
            raise ValueError(f"Unable to open video source: {video_path}")

        fps = cap.get(cv2.CAP_PROP_FPS)
        if fps <= 0 or np.isnan(fps):
            fps = 30.0
            warnings.append("FPS video tidak terbaca; diasumsikan 30")

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        duration = total_frames / fps if fps > 0 else 0.0

        # Waktu per tahap (detik) -> pipeline.timings_s, biar ketahuan bagian mana yang lambat.
        timings: Dict[str, float] = {}
        t_stage = time.perf_counter()
        court = CourtModel()
        court_info = None
        if custom_corners and len(custom_corners) == 4:
            court.set_homography_from_corners(custom_corners)
            calibration = "manual_corners"
            court_info = {"corners": [list(map(float, c)) for c in custom_corners]}
        else:
            calibration, court_info = self._auto_calibrate(video_path, court, warnings)
            if calibration is None:
                court.set_default_perspective(width, height)
                calibration = "default_perspective"
                warnings.append("Kalibrasi lapangan tidak valid (tanpa calibration_corners & deteksi otomatis "
                                "gagal/mati): koordinat lapangan, IN/OUT, dan kecepatan dikosongkan (null)")
        # Perspektif tebakan BUKAN kalibrasi -> semua yang butuh posisi di lapangan = tidak diketahui.
        court_reliable = calibration != "default_perspective"

        timings["court_calibration"] = time.perf_counter() - t_stage

        t_stage = time.perf_counter()
        detector, detector_name, device = self._make_detector(warnings)
        bounce_fn, bounce_name = self._make_bounce(warnings)
        timings["model_load"] = time.perf_counter() - t_stage
        classifier = InOutClassifier(court, doubles=(game_mode == "doubles"))

        track: Track = []                                   # per frame: (x, y) | None
        raw_trajectory: List[Tuple[int, float, float]] = []  # frame yang ada bola saja
        tracked: List[Tuple[int, float, float, float]] = []

        frame_idx = 0
        t_loop = time.perf_counter()
        t_detect = 0.0
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            # Posisi bola = hasil deteksi asli saja. BallTracker lama sengaja nggak dipakai: extrapolasinya
            # jalan terus tanpa batas waktu bola hilang (B02) -> titik palsu, bahkan di luar layar.
            # Celah pendek di-interpolasi sendiri oleh CatBoost bounce (spline) di dalam metodenya.
            t1 = time.perf_counter()
            detect_res = detector.detect(frame)
            t_detect += time.perf_counter() - t1
            if detect_res is not None:
                bx, by, conf = detect_res
                track.append((bx, by))
                raw_trajectory.append((frame_idx, bx, by))
                tracked.append((frame_idx, bx, by, conf))
            else:
                track.append(None)
            frame_idx += 1
            if progress_cb is not None and frame_idx % 5 == 0:
                progress_cb(frame_idx, total_frames)
            if frame_idx % 100 == 0:
                el = time.perf_counter() - t_start
                print(f"[VideoService] {frame_idx}/{total_frames} frame ({frame_idx / el:.1f} fps, {detector_name})")
        n_frames = frame_idx
        timings["ball_detection"] = t_detect
        timings["video_decode_other"] = (time.perf_counter() - t_loop) - t_detect
        if progress_cb is not None:
            progress_cb(n_frames, max(total_frames, n_frames))

        # ---------------- Bounce ----------------
        t_stage = time.perf_counter()
        detected_bounces = bounce_fn(track, raw_trajectory)
        timings["bounce_detection"] = time.perf_counter() - t_stage

        # ---------------- Speed: pukulan -> mantul ----------------
        t_stage = time.perf_counter()
        speed_method = (settings.VIDEO_SPEED_METHOD or "").lower()
        hit_pairs, speed_info = None, {}
        if not court_reliable:
            speed_method = None  # tanpa kalibrasi valid nggak ada speed sama sekali
        elif speed_method == "avg_hit_to_bounce":
            hit_pairs, speed_info = self._hits_for_bounces(cap, track, [b[0] for b in detected_bounces], fps,
                                                           warnings)
            if hit_pairs is None:
                speed_method = "instant_pre_bounce"
        elif speed_method != "instant_pre_bounce":
            warnings.append(f"VIDEO_SPEED_METHOD '{speed_method}' tidak dikenal; pakai instant_pre_bounce")
            speed_method = "instant_pre_bounce"
        timings["hit_speed"] = time.perf_counter() - t_stage

        t_stage = time.perf_counter()
        bounces: List[BounceEvent] = []
        for idx, (b_frame, px, py) in enumerate(sorted(detected_bounces)):
            court_coord = is_in = dist_cm = speed = hit_frame = None
            if court_reliable:
                cx, cy = court.pixel_to_court(px, py)
                is_in, dist_cm = classifier.classify((cx, cy))
                court_coord = Point2D(x=round(cx, 2), y=round(cy, 2))
                if speed_method == "avg_hit_to_bounce":
                    pair = hit_pairs.get(b_frame)
                    if pair is not None:
                        h_frame, feet = pair
                        speed, reason = speed_for_pair(court.pixel_to_court, feet, (px, py), b_frame - h_frame,
                                                       fps, settings.VIDEO_SPEED_MIN_KMH,
                                                       settings.VIDEO_SPEED_MAX_KMH)
                        if speed is not None:
                            hit_frame = h_frame
                        else:
                            speed_info[f"rejected_{reason}"] = speed_info.get(f"rejected_{reason}", 0) + 1
                elif speed_method == "instant_pre_bounce":
                    speed = self._speed_kmh(court, track, b_frame, px, py, fps)
            bounces.append(
                BounceEvent(
                    bounce_index=idx + 1,
                    frame_idx=b_frame,
                    timestamp=round(b_frame / fps, 3),
                    pixel_coord=Point2D(x=round(px, 1), y=round(py, 1)),
                    court_coord=court_coord,
                    speed_kmh=speed,
                    is_in=is_in,
                    distance_to_line_cm=dist_cm,
                    hit_frame_idx=hit_frame,
                )
            )

        # ---------------- Summary ----------------
        total_bounces = len(bounces)
        in_count = out_count = in_pct = None
        if court_reliable:
            in_count = sum(1 for b in bounces if b.is_in)
            out_count = sum(1 for b in bounces if b.is_in is False)
            in_pct = round((in_count / total_bounces * 100.0), 1) if total_bounces > 0 else 0.0
        speeds = [b.speed_kmh for b in bounces if b.speed_kmh is not None]
        summary = AnalysisSummary(
            total_shots=None,  # belum ada deteksi pukulan; jangan disamain dengan jumlah bounce
            total_bounces=total_bounces,
            in_count=in_count,
            out_count=out_count,
            in_percentage=in_pct,
            max_speed_kmh=round(max(speeds), 1) if speeds else None,
            avg_speed_kmh=round(float(np.mean(speeds)), 1) if speeds else None
        )

        # ---------------- Trajectory (merata sepanjang video) ----------------
        trajectory_points = []
        for f_idx, bx, by, conf in self._sample_evenly(tracked, settings.VIDEO_TRAJECTORY_SAMPLE_MAX):
            court_pt = None
            if court_reliable:
                cx, cy = court.pixel_to_court(bx, by)
                court_pt = Point2D(x=round(cx, 2), y=round(cy, 2))
            trajectory_points.append(TrajectoryPoint(
                frame_idx=f_idx,
                timestamp=round(f_idx / fps, 3),
                pixel=Point2D(x=round(bx, 1), y=round(by, 1)),
                court=court_pt,
                confidence=round(conf, 2)
            ))

        timings["postprocess"] = time.perf_counter() - t_stage
        elapsed = time.perf_counter() - t_start
        pipeline = {
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "original_filename": original_filename,
            "detector": detector_name,
            "tracknet_backend": getattr(detector, "backend", None),
            "bounce_method": bounce_name,
            "calibration": calibration,
            "game_mode": game_mode,  # garis samping IN/OUT: singles | doubles
            "court_reliable": court_reliable,  # false -> court_coord, IN/OUT, speed = null
            "court": court_info,
            # avg_hit_to_bounce = jarak kaki pemain yang mukul -> titik mantul / waktu terbang (speed rata-rata);
            # instant_pre_bounce = cara lama (1-3 frame sebelum mantul); null = kalibrasi nggak valid
            "speed_method": speed_method,
            "speed": {**speed_info, "bounces_with_speed": sum(1 for b in bounces if b.speed_kmh is not None)},
            "device": device,
            "frames_processed": n_frames,
            "frames_with_ball": len(tracked),
            "gap_fill": "none (trajectory = deteksi asli, frame tanpa deteksi dikosongkan)",
            "processing_seconds": round(elapsed, 1),
            "processing_fps": round(n_frames / elapsed, 2) if elapsed > 0 else None,
            # processing_seconds / durasi video. Contoh 95.3 = proses 95x lebih lama dari panjang video.
            # Beda dengan `fps` (frame rate video sumber) & `processing_fps` (kecepatan proses).
            "processing_to_video_ratio": round(elapsed / duration, 1) if duration > 0 else None,
            "timings_s": {k: round(v, 2) for k, v in timings.items()},
            # Resolusi waktu = 1 frame. timestamp bounce +-1 frame, bukan presisi milidetik.
            "timestamp_resolution_s": round(1.0 / fps, 4),
            "warnings": warnings,
        }

        response = VideoAnalysisResponse(
            video_id=self._video_id_from_path(video_path),
            filename=os.path.basename(video_path),
            fps=round(fps, 2),
            total_frames=total_frames,
            duration_seconds=round(duration, 2),
            bounces=bounces,
            summary=summary,
            trajectory_sample=trajectory_points,
            pipeline=pipeline
        )

        analysis_service.save_result(response)
        return response


video_service = VideoService()
