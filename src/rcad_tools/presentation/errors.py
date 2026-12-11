"""RFC 9457 problem-details responses and exception handlers."""

from http import HTTPStatus
from typing import Any, Final

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from rcad_tools.domain.errors import (
    AppError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
    UpstreamError,
    UpstreamTimeoutError,
)

PROBLEM_MEDIA_TYPE: Final = "application/problem+json"
INTERNAL_ERROR_DETAIL: Final = (
    "An unexpected error occurred. Quote the request_id when reporting it."
)

_STATUS_BY_ERROR: Final[dict[type[AppError], HTTPStatus]] = {
    NotFoundError: HTTPStatus.NOT_FOUND,
    ConflictError: HTTPStatus.CONFLICT,
    DomainValidationError: HTTPStatus.UNPROCESSABLE_CONTENT,
    UpstreamTimeoutError: HTTPStatus.GATEWAY_TIMEOUT,
    UpstreamError: HTTPStatus.BAD_GATEWAY,
}


def problem_body(
    *,
    status: int,
    detail: str,
    instance: str,
    request_id: str | None,
    title: str | None = None,
    type_: str = "about:blank",
    **extensions: Any,
) -> dict[str, Any]:
    """Build a problem-details document."""
    return {
        "type": type_,
        "title": title or HTTPStatus(status).phrase,
        "status": status,
        "detail": detail,
        "instance": instance,
        "request_id": request_id,
        **extensions,
    }


def problem_response(
    request: Request,
    *,
    status: int,
    detail: str,
    title: str | None = None,
    type_: str = "about:blank",
    headers: dict[str, str] | None = None,
    **extensions: Any,
) -> JSONResponse:
    """Render a problem-details response for ``request``."""
    body = problem_body(
        status=status,
        detail=detail,
        instance=request.url.path,
        request_id=getattr(request.state, "request_id", None),
        title=title,
        type_=type_,
        **extensions,
    )
    return JSONResponse(body, status_code=status, media_type=PROBLEM_MEDIA_TYPE, headers=headers)


def _status_for(error: AppError) -> HTTPStatus:
    for error_type in type(error).__mro__:
        if error_type in _STATUS_BY_ERROR:
            return _STATUS_BY_ERROR[error_type]
    return HTTPStatus.BAD_REQUEST


async def _handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)  # noqa: S101 - narrowed by handler registration
    extensions: dict[str, Any] = {}
    if isinstance(exc, DomainValidationError):
        extensions["errors"] = [{"field": exc.field, "message": exc.detail}]
    return problem_response(
        request,
        status=_status_for(exc),
        detail=exc.detail,
        title=exc.title,
        type_=f"/problems/{exc.code}",
        **extensions,
    )


def _field_path(location: tuple[int | str, ...]) -> str:
    parts = location[1:] if location and location[0] == "body" else location
    return ".".join(str(part) for part in parts) or "body"


async def _handle_request_validation(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    errors = [
        {"field": _field_path(tuple(error["loc"])), "message": error["msg"]}
        for error in exc.errors()
    ]
    return problem_response(
        request,
        status=HTTPStatus.UNPROCESSABLE_CONTENT,
        title="Validation error",
        detail="The request is invalid. See 'errors' for details.",
        type_="/problems/validation_error",
        errors=errors,
    )


async def _handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    return problem_response(
        request,
        status=exc.status_code,
        detail=str(exc.detail),
        headers=dict(exc.headers) if exc.headers else None,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Install handlers so every expected error renders as problem details.

    Unexpected exceptions are converted to a 500 problem by
    ``RequestContextMiddleware`` so that they also carry the request ID.
    """
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(RequestValidationError, _handle_request_validation)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
