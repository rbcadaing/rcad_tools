"""Request-context middleware: correlation IDs, access logs, last-resort errors.

Written as pure ASGI (not ``BaseHTTPMiddleware``) so it does not buffer
streaming responses and context variables propagate into the endpoint.
"""

import json
import re
import time
import uuid
from collections.abc import Iterable
from typing import Final

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from rcad_tools.presentation.errors import (
    INTERNAL_ERROR_DETAIL,
    PROBLEM_MEDIA_TYPE,
    problem_body,
)

REQUEST_ID_HEADER: Final = "X-Request-ID"
_VALID_REQUEST_ID: Final = re.compile(r"^[\x21-\x7e]{1,128}$")

access_logger = structlog.get_logger("rcad_tools.access")
error_logger = structlog.get_logger("rcad_tools.errors")


def resolve_request_id(candidate: str | None) -> str:
    """Return the client's ID if it is 1-128 visible ASCII chars, else a new UUID."""
    if candidate is not None and _VALID_REQUEST_ID.fullmatch(candidate):
        return candidate
    return str(uuid.uuid4())


class RequestContextMiddleware:
    """Binds a request ID to each HTTP request and logs its outcome."""

    def __init__(self, app: ASGIApp, *, skip_access_log: Iterable[str] = ()) -> None:
        self.app = app
        self.skip_access_log = frozenset(skip_access_log)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = resolve_request_id(Headers(scope=scope).get(REQUEST_ID_HEADER))
        scope.setdefault("state", {})["request_id"] = request_id
        started = time.perf_counter()
        status_code = 500
        response_started = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        with structlog.contextvars.bound_contextvars(request_id=request_id):
            try:
                await self.app(scope, receive, send_with_request_id)
            except Exception:
                error_logger.exception(
                    "unhandled_exception",
                    method=scope["method"],
                    path=scope["path"],
                    request_id=request_id,
                )
                if response_started:
                    raise
                await self._send_internal_error(scope, request_id, send_with_request_id)
            finally:
                if scope["path"] not in self.skip_access_log:
                    access_logger.info(
                        "request",
                        method=scope["method"],
                        path=scope["path"],
                        status=status_code,
                        duration_ms=round((time.perf_counter() - started) * 1000, 2),
                        request_id=request_id,
                    )

    @staticmethod
    async def _send_internal_error(scope: Scope, request_id: str, send: Send) -> None:
        body = json.dumps(
            problem_body(
                status=500,
                detail=INTERNAL_ERROR_DETAIL,
                instance=scope["path"],
                request_id=request_id,
            )
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 500,
                "headers": [
                    (b"content-type", PROBLEM_MEDIA_TYPE.encode()),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
