"""Application factory and composition root."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from rcad_tools import __version__
from rcad_tools.infrastructure.logging import configure_logging
from rcad_tools.infrastructure.lotto.browser import PlaywrightBrowserManager
from rcad_tools.infrastructure.persistence.database import create_engine, create_session_factory
from rcad_tools.infrastructure.settings import Settings
from rcad_tools.infrastructure.telemetry import setup_tracing
from rcad_tools.presentation import health
from rcad_tools.presentation.api.v1.router import router as api_v1_router
from rcad_tools.presentation.errors import register_exception_handlers
from rcad_tools.presentation.middleware import RequestContextMiddleware

if TYPE_CHECKING:
    from opentelemetry.sdk.trace.export import SpanExporter

HEALTH_PATHS = ("/health/live", "/health/ready")

logger = structlog.get_logger(__name__)


def create_app(
    settings: Settings | None = None, *, span_exporter: SpanExporter | None = None
) -> FastAPI:
    """Build a fully wired FastAPI application.

    Resources with a lifetime (the database engine, the shared browser) are created in the lifespan
    and exposed on ``app.state`` for the dependency providers. ``span_exporter``
    overrides the OTLP exporter when tracing is enabled (used by tests).
    """
    settings = settings or Settings()
    configure_logging(settings.log_level, settings.log_format)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        engine = create_engine(settings.database_url)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        # Chromium itself is launched on the first lotto check, not here.
        browser = PlaywrightBrowserManager(
            headless=settings.browser_headless, max_concurrency=settings.pcso_max_concurrency
        )
        app.state.browser = browser
        if tracing is not None:
            tracing.instrument_engine(engine)
        logger.info("startup", environment=settings.environment, version=__version__)
        try:
            yield
        finally:
            await browser.aclose()
            await engine.dispose()
            if tracing is not None:
                tracing.shutdown()
            logger.info("shutdown")

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(api_v1_router)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Request-ID", "Location"],
        )
    # Added last so it is the outermost user middleware: every response,
    # including CORS rejections and unhandled errors, gets a request ID.
    app.add_middleware(RequestContextMiddleware, skip_access_log=HEALTH_PATHS)
    tracing = setup_tracing(app, settings, exporter=span_exporter)

    return app
