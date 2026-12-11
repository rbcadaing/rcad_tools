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
    assert settings.pcso_url == "https://www.pcso.gov.ph/searchlottoresult.aspx"
    assert settings.pcso_timeout_seconds == 45
    assert settings.pcso_max_concurrency == 2
    assert settings.lotto_max_range_days == 366
    assert settings.browser_headless is False


def test_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RCAD_ENVIRONMENT", "production")
    monkeypatch.setenv("RCAD_DATABASE_URL", "sqlite+aiosqlite:///./other.db")
    monkeypatch.setenv("RCAD_LOG_FORMAT", "console")
    monkeypatch.setenv("RCAD_PORT", "9000")
    monkeypatch.setenv("RCAD_CORS_ORIGINS", '["https://example.com"]')
    monkeypatch.setenv("RCAD_PCSO_URL", "http://pcso.test/search.aspx")
    monkeypatch.setenv("RCAD_PCSO_TIMEOUT_SECONDS", "5.5")
    monkeypatch.setenv("RCAD_PCSO_MAX_CONCURRENCY", "4")
    monkeypatch.setenv("RCAD_LOTTO_MAX_RANGE_DAYS", "31")
    monkeypatch.setenv("RCAD_BROWSER_HEADLESS", "true")

    settings = Settings(_env_file=None)

    assert settings.environment == "production"
    assert settings.database_url == "sqlite+aiosqlite:///./other.db"
    assert settings.log_format == "console"
    assert settings.port == 9000
    assert settings.cors_origins == ["https://example.com"]
    assert settings.docs_enabled is False
    assert settings.pcso_url == "http://pcso.test/search.aspx"
    assert settings.pcso_timeout_seconds == 5.5
    assert settings.pcso_max_concurrency == 4
    assert settings.lotto_max_range_days == 31
    assert settings.browser_headless is True


def test_settings_rejects_invalid_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RCAD_LOG_FORMAT", "xml")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("RCAD_PCSO_TIMEOUT_SECONDS", "0"),
        ("RCAD_PCSO_MAX_CONCURRENCY", "0"),
        ("RCAD_LOTTO_MAX_RANGE_DAYS", "0"),
    ],
)
def test_lotto_settings_reject_non_positive(
    monkeypatch: pytest.MonkeyPatch, key: str, value: str
) -> None:
    monkeypatch.setenv(key, value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
