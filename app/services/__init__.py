"""Service package exports, loaded lazily to avoid adapter/engine cycles."""

__all__ = [
    "analysis_service", "AnalysisService", "live_service", "LiveService",
    "video_service", "VideoService",
]


def __getattr__(name):
    if name in {"analysis_service", "AnalysisService"}:
        from app.services.analysis_service import AnalysisService, analysis_service
        return {"analysis_service": analysis_service, "AnalysisService": AnalysisService}[name]
    if name in {"live_service", "LiveService"}:
        from app.services.live_service import LiveService, live_service
        return {"live_service": live_service, "LiveService": LiveService}[name]
    if name in {"video_service", "VideoService"}:
        from app.services.video_service import VideoService, video_service
        return {"video_service": video_service, "VideoService": VideoService}[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
