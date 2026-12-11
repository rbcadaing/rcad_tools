"""Scenarios from specs/request-observability (correlation IDs and access log)."""

import uuid

import httpx
import pytest
from fastapi import FastAPI
from structlog.testing import capture_logs

from rcad_tools.presentation.middleware import resolve_request_id


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    @app.get("/test/ok")
    async def ok() -> dict[str, str]:
        return {"status": "ok"}

    return app


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


async def test_client_request_id_is_echoed(client: httpx.AsyncClient) -> None:
    response = await client.get("/test/ok", headers={"X-Request-ID": "abc-123"})

    assert response.headers["x-request-id"] == "abc-123"


async def test_request_id_generated_when_missing(client: httpx.AsyncClient) -> None:
    response = await client.get("/test/ok")

    assert _is_uuid(response.headers["x-request-id"])


@pytest.mark.parametrize("bad_id", ["x" * 129, "has space", "tab\there", "ünïcode"])
def test_invalid_request_ids_are_replaced(bad_id: str) -> None:
    assert _is_uuid(resolve_request_id(bad_id))


async def test_overlong_request_id_replaced_end_to_end(client: httpx.AsyncClient) -> None:
    response = await client.get("/test/ok", headers={"X-Request-ID": "x" * 129})

    assert _is_uuid(response.headers["x-request-id"])


async def test_error_responses_also_carry_request_id(client: httpx.AsyncClient) -> None:
    response = await client.get("/nowhere", headers={"X-Request-ID": "err-1"})

    assert response.status_code == 404
    assert response.headers["x-request-id"] == "err-1"


async def test_exactly_one_access_log_entry_per_request(client: httpx.AsyncClient) -> None:
    with capture_logs() as logs:
        response = await client.get("/test/ok", headers={"X-Request-ID": "log-1"})

    entries = [log for log in logs if log["event"] == "request"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["method"] == "GET"
    assert entry["path"] == "/test/ok"
    assert entry["status"] == response.status_code == 200
    assert isinstance(entry["duration_ms"], float)
    assert entry["request_id"] == "log-1"


async def test_health_probes_are_not_access_logged(client: httpx.AsyncClient) -> None:
    with capture_logs() as logs:
        await client.get("/health/ready")

    assert not [log for log in logs if log["event"] == "request"]
