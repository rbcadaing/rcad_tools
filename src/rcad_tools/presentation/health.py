"""Liveness and readiness probes (unversioned, unauthenticated)."""

from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel

from rcad_tools.infrastructure.persistence.database import ping

router = APIRouter(prefix="/health", tags=["health"])

CheckStatus = Literal["ok", "unavailable"]


class LiveResponse(BaseModel):
    """Liveness probe result."""

    status: Literal["ok"] = "ok"


class ReadyResponse(BaseModel):
    """Readiness probe result with per-dependency checks."""

    status: CheckStatus
    checks: dict[str, CheckStatus]


@router.get("/live", summary="Liveness probe")
async def live() -> LiveResponse:
    """Report that the process can serve HTTP. Touches no dependencies."""
    return LiveResponse()


@router.get(
    "/ready",
    summary="Readiness probe",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadyResponse}},
)
async def ready(request: Request, response: Response) -> ReadyResponse:
    """Report whether every dependency needed to serve traffic is available."""
    database_ok = await ping(request.app.state.engine)
    checks: dict[str, CheckStatus] = {"database": "ok" if database_ok else "unavailable"}
    healthy = all(result == "ok" for result in checks.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadyResponse(status="ok" if healthy else "unavailable", checks=checks)
