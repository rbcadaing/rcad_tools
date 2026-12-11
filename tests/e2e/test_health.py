"""Scenarios from specs/service-health."""

from pathlib import Path

import httpx
import pytest
from structlog.testing import capture_logs

from rcad_tools.infrastructure.settings import Settings
from tests.conftest import sqlite_url


@pytest.fixture
def unreachable_db_settings(settings: Settings, tmp_path: Path) -> Settings:
    # A directory cannot be opened as a SQLite database: simulates an outage.
    return settings.model_copy(update={"database_url": sqlite_url(tmp_path)})


async def test_live_returns_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_returns_ok_when_database_responds(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "checks": {"database": "ok"}}


class TestDatabaseUnavailable:
    @pytest.fixture
    def settings(self, unreachable_db_settings: Settings) -> Settings:
        return unreachable_db_settings

    async def test_ready_returns_503(self, client: httpx.AsyncClient) -> None:
        response = await client.get("/health/ready")

        assert response.status_code == 503
        assert response.json() == {"status": "unavailable", "checks": {"database": "unavailable"}}

    async def test_live_still_returns_200(self, client: httpx.AsyncClient) -> None:
        response = await client.get("/health/live")

        assert response.status_code == 200


async def test_health_needs_no_credentials_and_is_unversioned(client: httpx.AsyncClient) -> None:
    assert (await client.get("/health/live")).status_code == 200
    assert (await client.get("/api/v1/health/live")).status_code == 404


async def test_probes_are_not_access_logged(client: httpx.AsyncClient) -> None:
    with capture_logs() as logs:
        await client.get("/health/live")
        await client.get("/health/ready")

    assert not [log for log in logs if log["event"] == "request"]
