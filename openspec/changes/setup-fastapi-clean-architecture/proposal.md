# Proposal

## Why

`rcad-tools` is an empty uv scaffold with a placeholder `main()`. Before any real features are built, the project needs a production-grade FastAPI foundation: clear layer boundaries, dependency injection, persistence, consistent errors, observability, and an automated quality gate. Getting these right now is far cheaper than retrofitting them once features depend on ad-hoc structure.

## What Changes

- Turn the package into a FastAPI service organised by **clean architecture**: `domain` (entities, value objects, repository ports, domain errors) → `application` (use cases, DTOs, unit-of-work port) → `infrastructure` (SQLAlchemy adapters, settings, logging) → `presentation` (FastAPI routers, schemas, exception handlers). Dependencies point inward only, enforced by an import-contract check.
- Add an **application factory** (`create_app()`) with lifespan-managed resources, typed settings from environment (`pydantic-settings`), and a composition root wiring adapters to ports via FastAPI dependencies.
- Add **async SQLite persistence** via SQLAlchemy 2.0 (`aiosqlite`) with a repository + unit-of-work pattern and **Alembic** migrations.
- Add an example **items** CRUD vertical slice under `/api/v1/items` exercising every layer, intended as the template for future features.
- Add **liveness/readiness** health endpoints.
- Add a uniform **error response** contract (RFC 9457 problem details) mapped from domain/application errors.
- Add **observability**: structured JSON logging (`structlog`), per-request correlation IDs (`X-Request-ID`), access logs, and an optional OpenTelemetry hook disabled by default.
- Add **developer tooling**: ruff (lint + format), mypy (strict), pytest with async + coverage, import-linter, pre-commit hooks.
- Add **delivery**: multi-stage uv-based Dockerfile running as non-root, `docker-compose.yml` for local runs with a persisted SQLite volume, and a GitHub Actions CI workflow (lint, type-check, tests, image build).
- Replace the placeholder console script so `rcad-tools` launches the API server via uvicorn.

## Capabilities

### New Capabilities
- `service-health`: liveness and readiness endpoints reporting process and database availability.
- `item-catalog`: create, read, list (paginated), update, and delete items through the versioned REST API.
- `api-error-responses`: a consistent problem-details error format and status-code mapping for validation, not-found, conflict, and unexpected errors.
- `request-observability`: request correlation IDs, structured request/access logging, and optional tracing.

### Modified Capabilities
<!-- None: no specs exist yet. -->

## Impact

- **Code**: `src/rcad_tools/` restructured into layered sub-packages; new `tests/`, `migrations/`, and tooling config. The placeholder `main()` is replaced.
- **Dependencies (runtime)**: fastapi, uvicorn[standard], pydantic, pydantic-settings, sqlalchemy[asyncio], aiosqlite, alembic, structlog; optional extra `otel` for OpenTelemetry.
- **Dependencies (dev)**: pytest, pytest-asyncio, pytest-cov, httpx, ruff, mypy, import-linter, pre-commit.
- **Systems**: new Docker image and Compose stack; new GitHub Actions workflow. Python 3.14 is retained; the Docker base image and CI must provide it.
- **Out of scope**: authentication/authorization, PostgreSQL or other server databases, caching, background jobs, and deployment to any specific cloud.
