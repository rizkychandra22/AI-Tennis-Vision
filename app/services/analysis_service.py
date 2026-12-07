import os
import re
import json
from typing import Optional, Dict, List
from app.core.config import settings
from app.schemas.analysis import VideoAnalysisResponse

_SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


class AnalysisService:
    """Service for storing, retrieving, and managing match analysis records."""

    def __init__(self):
        os.makedirs(settings.RESULTS_DIR, exist_ok=True)
        self._memory_cache: Dict[str, VideoAnalysisResponse] = {}

    def save_result(self, result: VideoAnalysisResponse):
        """Simpan hasil ke RESULTS_DIR/<video_id>.json.

        Ditulis ke file sementara dulu lalu di-rename (os.replace), jadi nggak pernah ada JSON setengah jadi.
        Kalau gagal, error DITERUSKAN (bukan cuma di-print) supaya job jadi 'failed' / endpoint balikin 500,
        bukan ngaku selesai padahal hasilnya nggak tersimpan.
        """
        if not _SAFE_ID.match(result.video_id or ""):
            raise ValueError(f"video_id tidak valid untuk nama file: {result.video_id!r}")
        os.makedirs(settings.RESULTS_DIR, exist_ok=True)
        file_path = os.path.join(settings.RESULTS_DIR, f"{result.video_id}.json")
        tmp_path = file_path + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write(result.model_dump_json(indent=2))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, file_path)
        except Exception:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise
        self._memory_cache[result.video_id] = result

    def list_results(self, limit: int = 50) -> List[VideoAnalysisResponse]:
        """Hasil analisis yang tersimpan di RESULTS_DIR, terbaru dulu (berdasarkan waktu file)."""
        try:
            files = [os.path.join(settings.RESULTS_DIR, f) for f in os.listdir(settings.RESULTS_DIR)
                     if f.endswith(".json")]
        except FileNotFoundError:
            return []
        files.sort(key=os.path.getmtime, reverse=True)
        out = []
        for fp in files:
            res = self.get_result(os.path.splitext(os.path.basename(fp))[0])
            if res is not None:
                out.append(res)
            if len(out) >= limit:
                break
        return out

    def get_result(self, video_id: str) -> Optional[VideoAnalysisResponse]:
        if not _SAFE_ID.match(video_id or ""):  # cegah path traversal lewat video_id
            return None
        if video_id in self._memory_cache:
            return self._memory_cache[video_id]

        file_path = os.path.join(settings.RESULTS_DIR, f"{video_id}.json")
        if os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    res = VideoAnalysisResponse.model_validate(data)
                    self._memory_cache[video_id] = res
                    return res
            except Exception:
                pass
        return None


analysis_service = AnalysisService()
