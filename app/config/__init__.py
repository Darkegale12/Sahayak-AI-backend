"""
Citizen AI Engine — Configuration Package.

Layer:
    Core → Configuration

Responsibility:
    Provides centralized, type-safe configuration loaded from
    environment variables via pydantic-settings. All modules
    import settings from this package rather than using os.getenv().
"""

from app.config.settings import get_settings, Settings

__all__ = ["get_settings", "Settings"]
