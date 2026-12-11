# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

uv manages everything; Python is pinned to 3.14.

```sh
uv sync --all-extras                 # deps incl. dev group and the optional `otel` extra (tracing tests need it)
uv run playwright install chromium   # browser for the lotto check and the `browser`-marked tests
uv run rcad-tools --reload           # run the API (uvicorn factory: rcad_tools.main:create_app)
uv run pytest                        # all tests; add --cov for coverage (fail_under = 90)
uv run pytest tests/e2e/test_items_api.py::TestCreateItem::test_valid_item_created   # single test
uv run ruff check . && uv run ruff format --check .
uv run mypy                          # strict, checks src/
uv run lint-imports                  # clean-architecture layer contracts
uv run alembic upgrade head          # apply migrations (DB URL from RCAD_DATABASE_URL)
uv run alembic revision --autogenerate -m "..."   # then review; `uv run alembic check` must be clean
uv run pre-commit run --all-files    # the same gate CI runs
uv run pytest -m live                # real check against pcso.gov.ph; deselected by default
```

## Architecture

Layered clean architecture under `src/rcad_tools/`: `presentation → infrastructure → application → domain`. import-linter (config in `pyproject.toml`) enforces that imports only point inward, and that `domain`/`application` never import fastapi, starlette, pydantic, sqlalchemy, structlog, uvicorn, alembic, opentelemetry, playwright or bs4. Keep those layers plain Python: dataclasses and `typing.Protocol` ports.

- **Composition root**: `main.py:create_app(settings, span_exporter=None)`. The engine and session factory are created in the lifespan and stored on `app.state`. `presentation/deps.py` builds a `SqlAlchemyUnitOfWork` per request and injects use cases via `Depends`. Tests swap pieces with `app.dependency_overrides` (e.g. `get_clock`).
- **Use cases** (`application/items/use_cases.py`) are classes with one `execute()`, holding a `UnitOfWork` (and a `Clock` where time matters). `async with uow:` rolls back unless `commit()` is called. `UnitOfWork.items` is a read-only Protocol property so concrete repositories type-check.
- **Errors**: raise subclasses of `domain/errors.py` (`NotFoundError`→404, `ConflictError`→409, `DomainValidationError`→422, `UpstreamError`→502, `UpstreamTimeoutError`→504). `presentation/errors.py` renders all errors as RFC 9457 `application/problem+json` with `request_id`. Unhandled exceptions become an opaque 500 inside `presentation/middleware.py` (not via an exception handler), so they still get `X-Request-ID`.
- **Middleware**: `RequestContextMiddleware` is pure ASGI (not `BaseHTTPMiddleware`). It resolves `X-Request-ID`, binds it to structlog contextvars, writes one access-log line per request (health paths skipped), and is added last so it is outermost.
- **Persistence**: async SQLAlchemy 2.x on SQLite (aiosqlite). `database.py:create_engine` disables the driver's implicit transactions and emits `BEGIN` itself so SAVEPOINTs work, and sets WAL/foreign_keys/busy_timeout. ORM models (`infrastructure/persistence/models.py`) are separate from domain entities; the repository maps between them. Prices are stored as integer cents, datetimes as naive UTC through `UTCDateTime`, and name uniqueness via a unique index on `name_normalized` (casefolded). `IntegrityError` maps to `ItemNameConflictError`. Never use `create_all`; schema changes go through Alembic (`migrations/env.py` renders `UTCDateTime` as `sa.DateTime()`).
- **Lotto check** (`POST /api/v1/lotto/check`): no persistence. `CheckLottoCombination` takes two domain ports, `LottoResultSource` (live) and `LottoResultsParser` (for a client-supplied `results_html`). `PcsoResultSource` drives Chromium through `PlaywrightBrowserManager`, which launches lazily on first use, is stored on `app.state.browser` and closed in the lifespan. PCSO's Akamai protection returns 403 to httpx and to every headless mode, so `browser_headless` defaults to `false` (Xvfb in Docker). Do not add stealth or evasion. `PcsoResultsParser` reads `#cphContainer_cpContent_GridView1` and fails closed: unreadable live pages give 502, unreadable supplied pages give 422. The form page already shows a table of recent draws, so the adapter waits for the postback navigation, not just for a table. E2E tests override `get_lotto_result_source`.
- **Logging/tracing**: `infrastructure/logging.py` routes stdlib and structlog through one renderer (JSON or console). `infrastructure/telemetry.py` lazily imports the OTel SDK and instrumentations only when `RCAD_OTEL_ENABLED=true`. FastAPI itself depends on `opentelemetry-api`, so only the SDK, exporter and instrumentation packages are optional.
- **Settings**: `infrastructure/settings.py`, `RCAD_` env prefix plus `.env`. Construct `Settings` once in `create_app` and pass it down; there is no module-level singleton. In tests, use `Settings(_env_file=None, ...)`.

## Tests

- `tests/unit`: domain and use cases against `tests/fakes.py` (`FakeUnitOfWork`, `FixedClock`). No I/O.
- `tests/integration`: repositories and UoW on real SQLite. The `session_factory` fixture joins an outer transaction with `join_transaction_mode="create_savepoint"` that is rolled back after each test.
- `tests/e2e`: HTTP via `httpx.ASGITransport` with the app lifespan. Every test copies a database migrated once per session (`tests/conftest.py`).
- `browser`-marked tests (`tests/integration/test_pcso_source.py`) run headless Chromium with `context.route` serving `tests/fixtures/pcso/` and aborting everything else. They skip when Chromium is missing. In those fixtures the `.pre-con` preloader is set to `display: none` because PCSO hides it with JavaScript, which is stripped. Without that, the overlay blocks clicks.
- Use `structlog.testing.capture_logs` to assert log events. Pass `request_id` explicitly in log calls you need to assert on, because capture bypasses the contextvars processor.

## Workflow

Changes are planned with OpenSpec (`openspec/`, schema `spec-driven`): specs live in `openspec/specs/` and in-flight changes in `openspec/changes/`. Use the `openspec-propose`, `openspec-apply-change` and `openspec-archive-change` skills. The adding-a-feature checklist in `README.md` lists the files a new vertical slice touches.
