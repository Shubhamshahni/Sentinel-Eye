"""Unit tests for configuration loading and environment variables."""

import os
from pathlib import Path
import pytest

from backend.app.core.config import Settings, get_settings


def test_settings_defaults():
    """Verify application settings have correct defaults."""
    settings = get_settings()
    assert settings.APP_NAME == "P-Senti"
    assert settings.APP_VERSION == "1.0.0"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert isinstance(settings.CORS_ORIGINS, list)
    assert len(settings.CORS_ORIGINS) >= 1


def test_settings_paths():
    """Verify base and data paths are properly resolved."""
    settings = get_settings()
    base_dir = settings.base_dir
    assert (base_dir / "backend").exists()
    assert (base_dir / "data").exists()

    assert settings.raw_data_path == settings.data_path / "raw"
    assert settings.processed_data_path == settings.data_path / "processed"
    assert settings.sample_data_path == settings.data_path / "sample"


def test_cors_origins_validator():
    """Verify JSON string or comma-separated CORS parsing."""
    s1 = Settings(CORS_ORIGINS='["http://localhost:3000", "http://localhost:5173"]')
    assert s1.CORS_ORIGINS == ["http://localhost:3000", "http://localhost:5173"]

    s2 = Settings(CORS_ORIGINS="http://localhost:3000,http://localhost:5173")
    assert s2.CORS_ORIGINS == ["http://localhost:3000", "http://localhost:5173"]


def test_custom_environment_overrides(monkeypatch: pytest.MonkeyPatch):
    """Verify that settings accept environment variable overrides."""
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("PORT", "9090")

    overridden_settings = Settings()
    assert overridden_settings.APP_ENV == "staging"
    assert overridden_settings.DEBUG is False
    assert overridden_settings.PORT == 9090
