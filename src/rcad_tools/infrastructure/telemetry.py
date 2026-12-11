"""Optional OpenTelemetry tracing.

OpenTelemetry is an optional extra (``rcad-tools[otel]``). Nothing here imports
it unless tracing is enabled, so the default install carries no tracing cost.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from fastapi import FastAPI
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SpanExporter
    from sqlalchemy.ext.asyncio import AsyncEngine

    from rcad_tools.infrastructure.settings import Settings

logger = structlog.get_logger(__name__)

EXCLUDED_URLS = "health/live,health/ready"


class Tracing:
    """Handle on an active tracer provider and its instrumentations."""

    def __init__(self, provider: TracerProvider) -> None:
        self.provider = provider
        self._sqlalchemy_instrumentor: object | None = None

    def instrument_engine(self, engine: AsyncEngine) -> None:
        """Emit spans for SQL statements run on ``engine``."""
        from opentelemetry.instrumentation.sqlalchemy import (  # noqa: PLC0415
            SQLAlchemyInstrumentor,
        )

        instrumentor = SQLAlchemyInstrumentor()  # type: ignore[no-untyped-call]
        instrumentor.instrument(engine=engine.sync_engine, tracer_provider=self.provider)
        self._sqlalchemy_instrumentor = instrumentor

    def shutdown(self) -> None:
        """Flush pending spans and remove the SQL instrumentation."""
        if self._sqlalchemy_instrumentor is not None:
            self._sqlalchemy_instrumentor.uninstrument()  # type: ignore[attr-defined]
            self._sqlalchemy_instrumentor = None
        self.provider.shutdown()


def setup_tracing(
    app: FastAPI, settings: Settings, *, exporter: SpanExporter | None = None
) -> Tracing | None:
    """Instrument ``app`` when tracing is enabled; return None otherwise.

    ``exporter`` replaces the OTLP exporter (tests pass an in-memory one) and is
    flushed synchronously.
    """
    if not settings.otel_enabled:
        return None

    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # noqa: PLC0415
    from opentelemetry.sdk.resources import Resource  # noqa: PLC0415
    from opentelemetry.sdk.trace import TracerProvider  # noqa: PLC0415
    from opentelemetry.sdk.trace.export import (  # noqa: PLC0415
        BatchSpanProcessor,
        SimpleSpanProcessor,
    )

    provider = TracerProvider(
        resource=Resource.create({"service.name": settings.otel_service_name})
    )
    if exporter is not None:
        provider.add_span_processor(SimpleSpanProcessor(exporter))
    else:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # noqa: PLC0415
            OTLPSpanExporter,
        )

        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.otel_endpoint))
        )

    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider, excluded_urls=EXCLUDED_URLS)
    logger.info("tracing_enabled", endpoint=settings.otel_endpoint)
    return Tracing(provider)
