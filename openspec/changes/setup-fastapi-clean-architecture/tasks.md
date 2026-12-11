# Tasks

## 1. Project scaffolding and tooling

- [x] 1.1 Add runtime dependencies (fastapi, uvicorn[standard], pydantic, pydantic-settings, sqlalchemy[asyncio], aiosqlite, alembic, structlog), an optional `otel` extra, and dev dependencies (pytest, pytest-asyncio, pytest-cov, httpx, ruff, mypy, import-linter, pre-commit) via `uv add`; verify `uv sync` succeeds on Python 3.14 and `uv.lock` is created
- [x] 1.2 Create the layer packages (`domain`, `application`, `infrastructure`, `presentation`) and `tests/{unit,integration,e2e}` with `conftest.py`; verify `uv run python -c "import rcad_tools.domain, rcad_tools.application, rcad_tools.infrastructure, rcad_tools.presentation"` succeeds
- [x] 1.3 Configure ruff, mypy (strict + pydantic plugin), pytest (asyncio auto mode, coverage `fail_under = 90`), and import-linter layer + forbidden-framework contracts in `pyproject.toml`; verify `uv run ruff check .`, `uv run mypy src`, and `uv run lint-imports` all pass
- [x] 1.4 Add `.pre-commit-config.yaml` (ruff, ruff-format, mypy, hygiene hooks) and extend `.gitignore` (`.env`, `data/`, `.coverage`, caches); verify `uv run pre-commit run --all-files` passes

## 2. Configuration, logging and application factory

- [x] 2.1 Implement `Settings` (pydantic-settings, `RCAD_` prefix, `.env`) per design §8 with unit tests for defaults and env overrides; verify `uv run pytest tests/unit -k settings` passes
- [x] 2.2 Implement structlog configuration (JSON/console renderers, stdlib routing) with a unit test asserting JSON output contains `timestamp`, `level`, `event`; verify the test passes
- [x] 2.3 Implement `create_app(settings)` with lifespan (engine/session factory on `app.state`, disposal on shutdown), CORS, docs disabled in production, and the `rcad-tools` console script launching uvicorn with `factory=True`; verify `uv run rcad-tools` starts and `/docs` loads in development

## 3. Error handling

- [x] 3.1 Define the `AppError` hierarchy (`NotFoundError`, `ConflictError`, `DomainValidationError`) in the domain layer
- [x] 3.2 Implement problem-details handlers for `AppError`, `RequestValidationError`, HTTP exceptions (404/405), and unhandled exceptions (generic 500, exception logged), including `instance` and `request_id`; verify e2e tests covering each scenario in `specs/api-error-responses/spec.md` pass

## 4. Request observability

- [x] 4.1 Implement pure-ASGI request-context middleware: resolve/validate/generate `X-Request-ID`, bind to structlog contextvars, set response header on all responses including errors; verify e2e tests for the supplied, missing, and invalid-ID scenarios pass
- [x] 4.2 Emit one access-log entry per non-health request (method, path, status, duration_ms, request_id) and disable uvicorn's access log; verify a test using captured logs asserts exactly one entry for `GET /api/v1/items` and none for `/health/ready`
- [x] 4.3 Implement lazy OpenTelemetry setup behind `OTEL_ENABLED` (FastAPI + SQLAlchemy instrumentation, OTLP exporter); verify a test shows the app starts without the `otel` extra imported when disabled, and an in-memory span exporter records a request span when enabled

## 5. Persistence foundation

- [x] 5.1 Implement async engine/session factory with SQLite pragmas (foreign_keys, WAL, busy_timeout) and the `Clock` port with a system implementation; verify an integration test reads the pragmas back
- [x] 5.2 Initialise Alembic with async `env.py` reading `Settings.database_url`; verify `uv run alembic upgrade head` runs against a fresh database file
- [x] 5.3 Add test fixtures: temp-file SQLite migrated once per session and per-test transaction rollback; verify a smoke integration test passes and leaves no rows behind

## 6. Health endpoints

- [x] 6.1 Implement `/health/live` and `/health/ready` (DB `SELECT 1` check, 200/503 bodies) outside `/api/v1`; verify e2e tests for every scenario in `specs/service-health/spec.md`, including readiness returning 503 when the DB is unreachable

## 7. Items vertical slice

- [x] 7.1 Domain: `ItemName` and `Money` value objects, `Item` entity, `ItemRepository` Protocol, `ItemNameConflict`/`ItemNotFound` errors; verify unit tests for trimming, length limits, casefold normalisation, price quantisation and negative-price rejection pass
- [x] 7.2 Application: `UnitOfWork` Protocol, DTOs, and use cases (Create, Get, List, Update, Delete) with in-memory fake repository/UoW; verify unit tests cover success, not-found, and conflict paths for each use case
- [x] 7.3 Infrastructure: `items` SQLAlchemy model (UUID string, `name_normalized` unique index, price in cents, UTC timestamps), Alembic migration, mapper, repository, and SQLAlchemy UoW mapping `IntegrityError` to conflict; verify integration tests for CRUD, ordering, pagination totals, and the unique-index race backstop pass
- [x] 7.4 Presentation: request/response schemas (price as string), `/api/v1/items` router with `Location` header on create, and dependency providers; verify e2e tests for every scenario in `specs/item-catalog/spec.md` pass, including persistence across an app restart on the same DB file
- [x] 7.5 Document the "add a feature" checklist (files per layer, migration, tests) in README; verify the listed paths match the items slice

## 8. Containerisation and CI

- [ ] 8.1 Write a multi-stage Dockerfile (python:3.14-slim, uv builder with `--frozen --no-dev`, non-root runtime, `HEALTHCHECK` on `/health/live`, entrypoint running `alembic upgrade head`) and `.dockerignore`; verify `docker build .` succeeds and the container reports healthy
- [ ] 8.2 Write `docker-compose.yml` with a named volume for `/app/data` and `.env` support; verify `docker compose up` serves `/health/ready` with 200 and an item created survives `docker compose restart`
- [x] 8.3 Add `.github/workflows/ci.yml` (setup-uv, cache, `uv sync --locked`, ruff, mypy, lint-imports, pytest with coverage, docker build) on push and pull_request to `main`; verify the workflow file passes `actionlint` (or a dry run) and the same commands pass locally

## 9. Documentation and final integration check

- [x] 9.1 Rewrite README (purpose, architecture diagram of layers, local setup, configuration table, running tests, Docker usage) and update CLAUDE.md commands/architecture; verify every documented command runs as written
- [x] 9.2 Run the full gate locally: `uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports && uv run pytest` with coverage ≥ 90%; verify all pass

## Workflow follow-up

- Archive the change after review so the four capability specs land in `openspec/specs/`.
