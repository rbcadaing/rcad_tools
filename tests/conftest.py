"""Shared test fixtures."""

import shutil
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI

from rcad_tools.infrastructure.settings import Settings
from rcad_tools.main import create_app

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def sqlite_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path.as_posix()}"


def run_migrations(database_url: str) -> None:
    """Upgrade ``database_url`` to the latest Alembic revision."""
    config = Config(PROJECT_ROOT / "alembic.ini")
    config.set_main_option("script_location", (PROJECT_ROOT / "migrations").as_posix())
    config.set_main_option("sqlalchemy.url", database_url)
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")


@pytest.fixture(scope="session")
def migrated_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A database migrated once per session; tests get their own copy."""
    path = tmp_path_factory.mktemp("template") / "template.db"
    run_migrations(sqlite_url(path))
    return path


@pytest.fixture
def database_url(tmp_path: Path, migrated_template: Path) -> str:
    target = tmp_path / "test.db"
    shutil.copyfile(migrated_template, target)
    return sqlite_url(target)


@pytest.fixture
def settings(database_url: str) -> Settings:
    return Settings(_env_file=None, environment="test", database_url=database_url)


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """HTTP client running the app in-process, with its lifespan."""
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="http://testserver") as http_client,
    ):
        yield http_client
