"""Scenarios from specs/api-error-responses."""

import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel, Field
from structlog.testing import capture_logs

from rcad_tools.domain.errors import (
    ConflictError,
    DomainValidationError,
    NotFoundError,
    UpstreamError,
    UpstreamTimeoutError,
)
from rcad_tools.infrastructure.logging import configure_logging

PROBLEM = "application/problem+json"
PROBLEM_FIELDS = {"type", "title", "status", "detail", "instance", "request_id"}


class Payload(BaseModel):
    name: str = Field(min_length=1)
    price: float = Field(ge=0)


@pytest.fixture
def app(app: FastAPI) -> FastAPI:
    @app.get("/test/not-found")
    async def not_found() -> None:
        raise NotFoundError("Thing 42 was not found.")

    @app.get("/test/conflict")
    async def conflict() -> None:
        raise ConflictError("An item with name 'x' already exists.")

    @app.get("/test/domain-invalid")
    async def domain_invalid() -> None:
        raise DomainValidationError("Must be positive.", field="price")

    @app.get("/test/upstream")
    async def upstream() -> None:
        raise UpstreamError("The results source could not be reached.")

    @app.get("/test/upstream-timeout")
    async def upstream_timeout() -> None:
        raise UpstreamTimeoutError("The results source did not respond in time.")

    @app.post("/test/validate")
    async def validate(payload: Payload) -> Payload:
        return payload

    @app.get("/test/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail: SELECT * FROM users")

    return app


async def test_not_found_error_is_problem_details(client: httpx.AsyncClient) -> None:
    response = await client.get("/test/not-found")

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM
    body = response.json()
    assert body.keys() >= PROBLEM_FIELDS
    assert body["status"] == 404
    assert body["instance"] == "/test/not-found"
    assert body["detail"] == "Thing 42 was not found."
    assert body["type"] == "/problems/not_found"
    assert body["request_id"] == response.headers["x-request-id"]


async def test_conflict_maps_to_409(client: httpx.AsyncClient) -> None:
    response = await client.get("/test/conflict")

    assert response.status_code == 409
    assert "name" in response.json()["detail"]


async def test_domain_validation_maps_to_422_with_field(client: httpx.AsyncClient) -> None:
    response = await client.get("/test/domain-invalid")

    assert response.status_code == 422
    assert response.json()["errors"] == [{"field": "price", "message": "Must be positive."}]


async def test_request_validation_lists_each_field(client: httpx.AsyncClient) -> None:
    response = await client.post("/test/validate", json={"name": "", "price": -1})

    assert response.status_code == 422
    assert response.headers["content-type"] == PROBLEM
    fields = {error["field"] for error in response.json()["errors"]}
    assert fields == {"name", "price"}
    assert all(error["message"] for error in response.json()["errors"])


async def test_malformed_json_names_body_and_position(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/test/validate",
        content=b'{\n  "name": "x",\n  "price": 1 2\n}',
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    assert response.headers["content-type"] == PROBLEM
    assert response.json()["errors"] == [
        {
            "field": "body",
            "message": (
                "Invalid JSON at line 3, column 14 (character 30): Expecting ',' delimiter"
            ),
        }
    ]


async def test_leading_zero_in_json_gets_a_hint(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/test/validate",
        content=b'{\n  "name": "x",\n  "price": 02\n}',
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["errors"] == [
        {
            "field": "body",
            "message": (
                "Invalid JSON at line 3, column 13 (character 29): numbers cannot have"
                " leading zeros. Write 2 instead of 02."
            ),
        }
    ]


async def test_unexpected_error_is_opaque_and_logged(client: httpx.AsyncClient) -> None:
    with capture_logs() as logs:
        response = await client.get("/test/boom")

    assert response.status_code == 500
    assert response.headers["content-type"] == PROBLEM
    body = response.json()
    assert "secret" not in response.text
    assert "Traceback" not in response.text
    assert body["request_id"] == response.headers["x-request-id"]
    errors = [log for log in logs if log["event"] == "unhandled_exception"]
    assert len(errors) == 1
    assert errors[0]["log_level"] == "error"
    assert errors[0]["exc_info"] is True


async def test_unexpected_error_log_carries_request_id(
    capsys: pytest.CaptureFixture[str], client: httpx.AsyncClient
) -> None:
    configure_logging("INFO", "json")  # bind the handler to capsys' stdout
    response = await client.get("/test/boom", headers={"X-Request-ID": "trace-me"})

    assert response.json()["request_id"] == "trace-me"
    output = capsys.readouterr().out
    error_lines = [line for line in output.splitlines() if "unhandled_exception" in line]
    assert error_lines
    assert '"request_id": "trace-me"' in error_lines[0]
    assert "RuntimeError" in error_lines[0]


async def test_unknown_path_is_problem_404(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM
    assert response.json()["request_id"] == response.headers["x-request-id"]


async def test_unsupported_method_is_problem_405(client: httpx.AsyncClient) -> None:
    response = await client.delete("/test/not-found")

    assert response.status_code == 405
    assert response.headers["content-type"] == PROBLEM
    assert "GET" in response.headers["allow"]


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/test/upstream", 502, "upstream_error"),
        ("/test/upstream-timeout", 504, "upstream_timeout"),
    ],
)
async def test_upstream_errors_map_to_gateway_statuses(
    client: httpx.AsyncClient, path: str, status: int, code: str
) -> None:
    response = await client.get(path)

    assert response.status_code == status
    assert response.headers["content-type"] == PROBLEM
    body = response.json()
    assert body.keys() >= PROBLEM_FIELDS
    assert body["status"] == status
    assert body["type"] == f"/problems/{code}"
    assert body["request_id"] == response.headers["x-request-id"]
