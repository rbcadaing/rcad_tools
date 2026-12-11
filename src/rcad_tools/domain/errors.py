"""Base error hierarchy shared by the domain and application layers.

Each error carries a stable ``code`` and a human-readable ``detail``; the
presentation layer maps error classes to HTTP status codes.
"""

from typing import ClassVar


class AppError(Exception):
    """Base class for expected, client-facing errors."""

    code: ClassVar[str] = "app_error"
    title: ClassVar[str] = "Application error"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class NotFoundError(AppError):
    """A requested resource does not exist."""

    code = "not_found"
    title = "Resource not found"


class ConflictError(AppError):
    """The request conflicts with the current state, e.g. a uniqueness rule."""

    code = "conflict"
    title = "Conflict"


class DomainValidationError(AppError):
    """Input violates a domain invariant."""

    code = "validation_error"
    title = "Validation error"

    def __init__(self, detail: str, *, field: str | None = None) -> None:
        super().__init__(detail)
        self.field = field


class UpstreamError(AppError):
    """A system this service depends on failed or returned something unusable."""

    code = "upstream_error"
    title = "Upstream service error"


class UpstreamTimeoutError(UpstreamError):
    """A system this service depends on did not respond in time."""

    code = "upstream_timeout"
    title = "Upstream service timed out"
