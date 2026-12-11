# rcad-tools

A FastAPI service built on clean architecture: a small, fully tested "items" catalog that serves as the template for real features. It includes async SQLite persistence, Alembic migrations, RFC 9457 error responses, structured logging with request IDs, and optional OpenTelemetry tracing.

## Architecture

Code lives in four layers. Dependencies only point inward, and `uv run lint-imports` fails the build if they don't.

```
presentation   FastAPI routers, Pydantic schemas, middleware, error handlers, DI providers
     │
infrastructure SQLAlchemy models/repositories/unit of work, settings, logging, telemetry
     │
application    use cases, commands/views, UnitOfWork port            (framework-free)
     │
domain         entities, value objects, repository ports, errors      (framework-free)
```

- `src/rcad_tools/main.py`: `create_app()`, the composition root. It creates the engine in the app lifespan, registers error handlers, and adds the request-context middleware.
- `src/rcad_tools/presentation/deps.py`: binds ports to adapters through FastAPI `Depends`. Tests override these.
- Domain and application code raise `NotFoundError` / `ConflictError` / `DomainValidationError`, and `presentation/errors.py` turns them into `application/problem+json` responses.

## Requirements

- [uv](https://docs.astral.sh/uv/) 0.13+. It installs Python 3.14 for you.
- Docker (optional), for the container workflow.

## Local development

```sh
uv sync --all-extras                  # install runtime + dev deps (and the optional otel extra)
uv run pre-commit install             # run lint/type checks on every commit
uv run alembic upgrade head           # create/upgrade ./data/app.db
uv run rcad-tools --reload            # http://127.0.0.1:8000/docs
```

Try it:

```sh
curl -X POST localhost:8000/api/v1/items -H 'content-type: application/json' \
     -d '{"name": "Widget", "price": "9.99"}'
curl localhost:8000/api/v1/items
curl localhost:8000/health/ready
```

## Configuration

Settings are read from `RCAD_`-prefixed environment variables or a `.env` file. See `.env.example`.

| Variable | Default | Notes |
|---|---|---|
| `RCAD_ENVIRONMENT` | `development` | `development`, `test` or `production`. `/docs` is disabled in production. |
| `RCAD_HOST` / `RCAD_PORT` | `127.0.0.1` / `8000` | Bind address for `rcad-tools`. |
| `RCAD_DATABASE_URL` | `sqlite+aiosqlite:///./data/app.db` | The parent directory is created automatically. |
| `RCAD_LOG_LEVEL` | `INFO` | |
| `RCAD_LOG_FORMAT` | `json` | `json` (one object per line) or `console`. |
| `RCAD_CORS_ORIGINS` | `[]` | JSON list, e.g. `["http://localhost:3000"]`. |
| `RCAD_OTEL_ENABLED` | `false` | Needs the `otel` extra (`uv sync --extra otel`). |
| `RCAD_OTEL_ENDPOINT` | none | OTLP/HTTP traces endpoint, e.g. `http://localhost:4318/v1/traces`. |
| `RCAD_OTEL_SERVICE_NAME` | `rcad-tools` | |

## API

| Method | Path | |
|---|---|---|
| `GET` | `/health/live` | Liveness probe. Never touches dependencies. |
| `GET` | `/health/ready` | Readiness probe. Returns 503 if the database is unreachable. |
| `POST` | `/api/v1/items` | Create. Returns 201 with a `Location` header; 409 on a duplicate name (case-insensitive). |
| `GET` | `/api/v1/items?limit=20&offset=0` | List in creation order. `limit` is 1–100. |
| `GET` | `/api/v1/items/{id}` | Fetch one item. |
| `PATCH` | `/api/v1/items/{id}` | Partial update. Send `"description": null` to clear it. |
| `DELETE` | `/api/v1/items/{id}` | Returns 204. |

Prices are decimals with at most two places and are returned as strings (`"9.99"`). Every response carries `X-Request-ID`: the one you sent (1–128 visible ASCII characters), or a generated UUID.

## Testing and quality checks

```sh
uv run pytest                                   # all tests
uv run pytest tests/unit                        # fast, no I/O
uv run pytest tests/e2e/test_items_api.py::TestCreateItem::test_valid_item_created
uv run pytest --cov                             # with coverage (fails under 90%)

uv run ruff check . && uv run ruff format --check .
uv run mypy                                     # strict
uv run lint-imports                             # layer contracts
uv run alembic check                            # models and migrations agree
```

Tests are split into `tests/unit` (domain and use cases against in-memory fakes from `tests/fakes.py`), `tests/integration` (repositories on real SQLite, rolled back after every test) and `tests/e2e` (HTTP through the whole app). Each test gets its own copy of a database that is migrated once per session.

## Docker

```sh
docker compose up --build            # http://localhost:8000, data kept in the rcad-data volume
API_HOST_PORT=9000 docker compose up # publish on another host port
```

The image is a multi-stage build on `python:3.14-slim`. It runs as an unprivileged user, applies `alembic upgrade head` on start, and reports health through `/health/live`. SQLite allows a single writer, so run one replica.

## CI

`.github/workflows/ci.yml` runs on pushes and pull requests to `main`. It runs ruff, mypy, import contracts, a migration drift check and the tests with coverage, then builds the image and smoke-tests `/health/ready`.

## Adding a feature

The `items` slice is the reference implementation. A new resource (say `orders`) touches the same places in each layer, from the inside out:

| Layer | Create / change | Items example |
|---|---|---|
| Domain | Entity, value objects, repository `Protocol`, specific errors (subclass `NotFoundError` / `ConflictError` / `DomainValidationError`) | `src/rcad_tools/domain/items/{entities,value_objects,repository,errors}.py` |
| Application | Commands/views, one use-case class per action; add the repository to the `UnitOfWork` port | `src/rcad_tools/application/items/{dto,use_cases}.py`, `src/rcad_tools/application/unit_of_work.py` |
| Infrastructure | ORM model, repository adapter, expose it on `SqlAlchemyUnitOfWork` | `src/rcad_tools/infrastructure/persistence/{models,items_repository,unit_of_work}.py` |
| Migration | `uv run alembic revision --autogenerate -m "create orders table"`, then review the file | `migrations/versions/*_create_items_table.py` |
| Presentation | Pydantic schemas, router, use-case providers; include the router in the v1 aggregate | `src/rcad_tools/presentation/api/v1/items/{schemas,router}.py`, `src/rcad_tools/presentation/deps.py`, `src/rcad_tools/presentation/api/v1/router.py` |
| Tests | Unit (domain + use cases with fakes), integration (repository on SQLite), e2e (HTTP) | `tests/unit/domain/test_items.py`, `tests/unit/application/test_item_use_cases.py`, `tests/integration/test_item_persistence.py`, `tests/e2e/test_items_api.py`; fakes in `tests/fakes.py` |

Rules that keep the slice clean:

- Domain and application code never import FastAPI, Pydantic, SQLAlchemy or structlog. `uv run lint-imports` enforces this.
- Map new domain errors to HTTP only by subclassing the base errors. `presentation/errors.py` turns them into problem-details responses.
- Never use `metadata.create_all`. Schema changes always go through an Alembic migration, and `uv run alembic check` must report no differences.
