import json
import os
import uuid
from datetime import datetime
from typing import List, Optional, Tuple

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from app.core.config import settings
from app.schemas.analysis import (
    AnalysisJobStatus,
    AnalysisListItem,
    AnalysisSummary,
    BounceEvent,
    Point2D,
    VideoAnalysisResponse,
)
from app.services.analysis_service import analysis_service
from app.services.job_service import job_service
from app.services.video_service import resolve_game_mode, video_service

router = APIRouter()

VIDEO_EXTS = (".mp4", ".mov", ".avi", ".mkv", ".webm")


# ---------------------------------------------------------------------- #
# Helper upload
# ---------------------------------------------------------------------- #
def _parse_corners(calibration_corners: Optional[str]) -> Optional[List[Tuple[float, float]]]:
    """calibration_corners harus JSON 4 titik [[x,y],...]. Format salah -> 400 (bukan diam-diam diabaikan)."""
    if not calibration_corners:
        return None
    try:
        parsed = json.loads(calibration_corners)
        if not (isinstance(parsed, list) and len(parsed) == 4):
            raise ValueError("harus berisi tepat 4 titik")
        return [(float(pt[0]), float(pt[1])) for pt in parsed]
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"calibration_corners tidak valid ({e}). Format: [[x,y],[x,y],[x,y],[x,y]] "
                   f"urutan kiri-jauh, kanan-jauh, kanan-dekat, kiri-dekat."
        )


def _parse_game_mode(game_mode: Optional[str]) -> Optional[str]:
    """game_mode opsional: singles | doubles (huruf besar/kecil bebas). Kosong -> default server."""
    if not game_mode:
        return None
    try:
        return resolve_game_mode(game_mode)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


def _save_upload(file: UploadFile) -> str:
    """Simpan upload ke UPLOAD_DIR sebagai <uuid><ext>, dengan batas ukuran MAX_UPLOAD_MB."""
    name = file.filename or ""
    ext = os.path.splitext(name)[1].lower()
    if ext not in VIDEO_EXTS:
        raise HTTPException(status_code=400,
                            detail=f"Format video tidak didukung. Pakai: {', '.join(VIDEO_EXTS)}")
    path = os.path.join(settings.UPLOAD_DIR, f"{uuid.uuid4()}{ext}")
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    written = 0
    try:
        with open(path, "wb") as out:
            while True:
                chunk = file.file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > limit:
                    raise HTTPException(status_code=413,
                                        detail=f"Video terlalu besar (maks {settings.MAX_UPLOAD_MB} MB)")
                out.write(chunk)
    except BaseException:
        try:
            os.remove(path)
        except OSError:
            pass
        raise
    return path


def _remove_upload(path: str):
    if not settings.KEEP_UPLOADS:
        try:
            os.remove(path)
        except OSError:
            pass


# ---------------------------------------------------------------------- #
# Endpoint
# ---------------------------------------------------------------------- #
@router.post("/jobs", response_model=AnalysisJobStatus, status_code=202)
def create_analysis_job(
    file: UploadFile = File(...),
    calibration_corners: Optional[str] = Form(None),
    game_mode: Optional[str] = Form(None, description="singles (default) atau doubles: garis samping IN/OUT"),
):
    """Upload video, proses di BACKGROUND. Langsung balikin job_id (== video_id hasil nanti).
    Cek progres di GET /analysis/jobs/{job_id}; kalau status "done", ambil hasil di result_url.
    """
    corners = _parse_corners(calibration_corners)
    mode = _parse_game_mode(game_mode)
    path = _save_upload(file)
    try:
        return job_service.submit(path, file.filename, corners, mode)
    except Exception:
        _remove_upload(path)
        raise


@router.get("/jobs/{job_id}", response_model=AnalysisJobStatus)
def get_analysis_job(job_id: str):
    """Status job: queued | processing | done | failed, plus progres (0-1) dan perkiraan sisa waktu."""
    job = job_service.get(job_id)
    if not job:
        # Job state can be missing after a deployment or a storage reset even if
        # the completed analysis JSON is still present on the persistent volume.
        result = analysis_service.get_result(job_id)
        if result is not None:
            pipeline = result.pipeline or {}
            created_at = pipeline.get("created_at") or datetime.now().astimezone().isoformat(timespec="seconds")
            return AnalysisJobStatus(
                job_id=job_id,
                status="done",
                filename=pipeline.get("original_filename") or result.filename,
                created_at=created_at,
                started_at=None,
                finished_at=created_at,
                frames_done=result.total_frames,
                total_frames=result.total_frames,
                progress=1.0,
                eta_seconds=0.0,
                queue_position=None,
                error=None,
                result_url=f"{settings.API_STR}/analysis/result/{job_id}",
            )
        raise HTTPException(
            status_code=404,
            detail=f"Job {job_id} tidak ditemukan. Statusnya tidak tersimpan dan hasil analisis belum tersedia.",
        )
    return job


@router.get("/jobs", response_model=List[AnalysisJobStatus])
def list_analysis_jobs(limit: int = Query(50, ge=1, le=500)):
    """Daftar job sejak server terakhir jalan, terbaru dulu."""
    return job_service.list(limit)


@router.get("/results", response_model=List[AnalysisListItem])
def list_analysis_results(limit: int = Query(50, ge=1, le=500)):
    """Ringkasan semua hasil analisis yang tersimpan (buat halaman History), terbaru dulu."""
    items = []
    for r in analysis_service.list_results(limit):
        pl = r.pipeline or {}
        items.append(AnalysisListItem(
            video_id=r.video_id,
            filename=r.filename,
            original_filename=pl.get("original_filename"),
            created_at=pl.get("created_at"),
            duration_seconds=r.duration_seconds,
            total_bounces=r.summary.total_bounces,
            in_count=r.summary.in_count,
            out_count=r.summary.out_count,
            in_percentage=r.summary.in_percentage,
            max_speed_kmh=r.summary.max_speed_kmh,
            detector=pl.get("detector"),
            calibration=pl.get("calibration"),
            game_mode=pl.get("game_mode"),
        ))
    return items


@router.post("/analyze", response_model=VideoAnalysisResponse)
def analyze_video(
    file: UploadFile = File(...),
    calibration_corners: Optional[str] = Form(None),
    game_mode: Optional[str] = Form(None, description="singles (default) atau doubles: garis samping IN/OUT"),
):
    """Upload video dan TUNGGU sampai selesai (versi lama, tetap dipertahankan).
    Untuk video yang agak panjang pakai POST /analysis/jobs, karena TrackNet di CPU lambat.
    Endpoint ini sekarang `def` biasa -> jalan di threadpool, jadi server tetap responsif
    (live streaming & request lain nggak ikut nunggu).
    """
    corners = _parse_corners(calibration_corners)
    mode = _parse_game_mode(game_mode)
    path = _save_upload(file)
    try:
        return video_service.process_video(path, custom_corners=corners, original_filename=file.filename,
                                           game_mode=mode)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {type(e).__name__}: {e}")
    finally:
        _remove_upload(path)


@router.get("/result/{video_id}", response_model=VideoAnalysisResponse)
def get_analysis_result(video_id: str):
    """Retrieve saved analysis result by video_id."""
    result = analysis_service.get_result(video_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Analysis for video {video_id} not found.")
    return result


@router.get("/sample", response_model=VideoAnalysisResponse)
def get_sample_analysis():
    """Provides a realistic sample analysis response for rapid frontend testing."""
    bounces = [
        BounceEvent(
            bounce_index=1,
            frame_idx=45,
            timestamp=1.5,
            pixel_coord=Point2D(x=620.0, y=710.0),
            court_coord=Point2D(x=7.4, y=-1.8),
            speed_kmh=142.5,
            is_in=True,
            distance_to_line_cm=-32.4
        ),
        BounceEvent(
            bounce_index=2,
            frame_idx=92,
            timestamp=3.06,
            pixel_coord=Point2D(x=410.0, y=520.0),
            court_coord=Point2D(x=-6.8, y=2.9),
            speed_kmh=128.0,
            is_in=True,
            distance_to_line_cm=-18.6
        ),
        BounceEvent(
            bounce_index=3,
            frame_idx=138,
            timestamp=4.6,
            pixel_coord=Point2D(x=780.0, y=740.0),
            court_coord=Point2D(x=8.9, y=3.7),
            speed_kmh=136.2,
            is_in=True,
            distance_to_line_cm=-4.2
        ),
        BounceEvent(
            bounce_index=4,
            frame_idx=184,
            timestamp=6.13,
            pixel_coord=Point2D(x=340.0, y=490.0),
            court_coord=Point2D(x=-11.95, y=-2.1),
            speed_kmh=151.8,
            is_in=False,
            distance_to_line_cm=6.5
        )
    ]

    summary = AnalysisSummary(
        total_shots=4,
        total_bounces=4,
        in_count=3,
        out_count=1,
        in_percentage=75.0,
        max_speed_kmh=151.8,
        avg_speed_kmh=139.6
    )

    return VideoAnalysisResponse(
        video_id="sample-demo-rally-001",
        filename="tennis_rally_sample.mp4",
        fps=30.0,
        total_frames=240,
        duration_seconds=8.0,
        bounces=bounces,
        summary=summary,
        trajectory_sample=[]
    )
