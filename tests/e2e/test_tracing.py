"""Scenarios from specs/request-observability (optional tracing)."""

import subprocess
import sys
import textwrap
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from rcad_tools.infrastructure.settings import Settings
from rcad_tools.main import create_app


def _run_isolated(script: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(script)],
        capture_output=True,
        text=True,
        check=False,
    )


def test_tracing_disabled_loads_no_tracing_machinery() -> None:
    result = _run_isolated(
        """
        import sys
        from rcad_tools.infrastructure.settings import Settings
        from rcad_tools.main import create_app

        create_app(Settings(_env_file=None))
        heavy = ("opentelemetry.sdk", "opentelemetry.exporter", "opentelemetry.instrumentation")
        loaded = sorted(m for m in sys.modules if m.startswith(heavy))
        assert not loaded, loaded
        """
    )

    assert result.returncode == 0, result.stderr


def test_service_runs_without_the_otel_extra(tmp_path: Path) -> None:
    db = (tmp_path / "x.db").as_posix()
    result = _run_isolated(
        f"""
        import asyncio, sys
        from importlib.abc import MetaPathFinder

        # FastAPI itself depends on opentelemetry-api; the optional "otel" extra
        # adds the SDK, exporter and instrumentations. Simulate it being absent.
        EXTRA = ("opentelemetry.sdk", "opentelemetry.exporter", "opentelemetry.instrumentation")

        class BlockOtelExtra(MetaPathFinder):
            def find_spec(self, name, path=None, target=None):
                if name.startswith(EXTRA):
                    raise ModuleNotFoundError(name)
                return None

        sys.meta_path.insert(0, BlockOtelExtra())

        import httpx
        from rcad_tools.infrastructure.settings import Settings
        from rcad_tools.main import create_app

        async def main():
            app = create_app(Settings(_env_file=None, database_url="sqlite+aiosqlite:///{db}"))
            transport = httpx.ASGITransport(app=app)
            async with app.router.lifespan_context(app), httpx.AsyncClient(
                transport=transport, base_url="http://t"
            ) as client:
                response = await client.get("/nowhere")
                assert response.status_code == 404, response.status_code

        asyncio.run(main())
        assert not any(m.startswith(EXTRA) for m in sys.modules)
        """
    )

    assert result.returncode == 0, result.stderr


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def app(settings: Settings, exporter: InMemorySpanExporter) -> FastAPI:
    traced = create_app(settings.model_copy(update={"otel_enabled": True}), span_exporter=exporter)

    @traced.get("/test/ok")
    async def ok() -> dict[str, str]:
        return {"status": "ok"}

    return traced


async def test_request_span_exported_and_response_unchanged(
    client: httpx.AsyncClient, exporter: InMemorySpanExporter
) -> None:
    response = await client.get("/test/ok", headers={"X-Request-ID": "span-1"})

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["x-request-id"] == "span-1"
    server_spans = [s for s in exporter.get_finished_spans() if s.kind.name == "SERVER"]
    assert len(server_spans) == 1
    assert server_spans[0].attributes is not None
    assert server_spans[0].attributes.get("http.route") == "/test/ok"
