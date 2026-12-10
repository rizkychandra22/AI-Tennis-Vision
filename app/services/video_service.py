"""Compatibility exports for the relocated upload adapter."""

from app.services.adapters.upload.service import GAME_MODES, VideoService, resolve_game_mode, video_service

__all__ = ["GAME_MODES", "VideoService", "resolve_game_mode", "video_service"]
