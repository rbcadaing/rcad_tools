"""Typed application settings loaded from the environment."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "production"]
LogFormat = Literal["json", "console"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Runtime configuration.

    Every field can be set with an ``RCAD_``-prefixed environment variable
    (for example ``RCAD_DATABASE_URL``) or in a ``.env`` file. List values
    such as ``RCAD_CORS_ORIGINS`` are given as JSON.
    """

    model_config = SettingsConfigDict(
        env_prefix="RCAD_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    app_name: str = "rcad-tools"
    environment: Environment = "development"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)

    database_url: str = "sqlite+aiosqlite:///./data/app.db"

    log_level: LogLevel = "INFO"
    log_format: LogFormat = "json"

    otel_enabled: bool = False
    otel_endpoint: str | None = None
    otel_service_name: str = "rcad-tools"

    cors_origins: list[str] = Field(default_factory=list)

    pcso_url: str = "https://www.pcso.gov.ph/searchlottoresult.aspx"
    pcso_timeout_seconds: float = Field(default=45, gt=0)
    pcso_max_concurrency: int = Field(default=2, ge=1)
    lotto_max_range_days: int = Field(default=366, ge=1)
    # PCSO's bot protection blocks headless browsers, so the default is a
    # visible window (under Xvfb where there is no display).
    browser_headless: bool = False

    @property
    def docs_enabled(self) -> bool:
        """Interactive API docs are served everywhere except production."""
        return self.environment != "production"
