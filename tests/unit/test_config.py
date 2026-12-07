"""Unit tests for configuration loading."""

from app.config.settings import Settings, get_settings


def test_settings_initialization():
    settings = get_settings()
    assert settings.app.app_name in {"sahayak-ai-engine", "citizen-ai-engine"}
    assert settings.server.port == 8000
    assert bool(settings.ai.default_model)
