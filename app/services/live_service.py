"""Compatibility exports for the relocated live adapter."""

from app.services.adapters.live.service import LiveService, live_service

__all__ = ["LiveService", "live_service"]
