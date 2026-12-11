import os

import pytest
from pydantic import ValidationError

from rcad_tools.infrastructure.settings import Settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in [k for k in os.environ if k.startswith("RCAD_")]:
        monkeypatch.delenv(key)


def test_settings_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.environment == "development"
    assert settings.database_url == "sqlite+aiosqlite:///./data/app.db"
    assert settings.log_level == "INFO"
    assert settings.log_format == "json"
    assert settings.otel_enabled is False
    assert settings.cors_origins == []
    assert settings.docs_enabled is True


def test_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RCAD_ENVIRONMENT", "production")
    monkeypatch.setenv("RCAD_DATABASE_URL", "sqlite+aiosqlite:///./other.db")
    monkeypatch.setenv("RCAD_LOG_FORMAT", "console")
    monkeypatch.setenv("RCAD_PORT", "9000")
    monkeypatch.setenv("RCAD_CORS_ORIGINS", '["https://example.com"]')

    settings = Settings(_env_file=None)

    assert settings.environment == "production"
    assert settings.database_url == "sqlite+aiosqlite:///./other.db"
    assert settings.log_format == "console"
    assert settings.port == 9000
    assert settings.cors_origins == ["https://example.com"]
    assert settings.docs_enabled is False


def test_settings_rejects_invalid_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RCAD_LOG_FORMAT", "xml")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
