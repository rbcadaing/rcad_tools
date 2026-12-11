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
uv run playwright install chromium    # browser for the live lotto check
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
| `RCAD_PCSO_URL` | `https://www.pcso.gov.ph/searchlottoresult.aspx` | PCSO lotto results search used by the live check. |
| `RCAD_PCSO_TIMEOUT_SECONDS` | `45` | Whole live fetch (load, submit, wait). Exceeding it returns 504. |
| `RCAD_PCSO_MAX_CONCURRENCY` | `2` | Browser pages open at once; further checks wait. |
| `RCAD_LOTTO_MAX_RANGE_DAYS` | `366` | Longest date range a check accepts, counting both ends. |
| `RCAD_BROWSER_HEADLESS` | `false` | PCSO blocks headless browsers, so a visible Chromium window opens for each live check. `true` hides it, but live checks then fail with 502. |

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
| `POST` | `/api/v1/lotto/check` | Check a lotto combination against PCSO draws. See below. |

Prices are decimals with at most two places and are returned as strings (`"9.99"`). Every response carries `X-Request-ID`: the one you sent (1–128 visible ASCII characters), or a generated UUID.

### Lotto check

`POST /api/v1/lotto/check` lists every Ultra Lotto 6/58, Grand Lotto 6/55, Superlotto 6/49, Megalotto 6/45 and Lotto 6/42 draw in a date range that shares at least one number with your combination. Digit games (6D, 4D, 3D, 2D) are ignored.

```sh
curl -X POST localhost:8000/api/v1/lotto/check -H 'content-type: application/json' \
     -d '{"start_date": "2026-11-01", "end_date": "2026-11-30", "combination": [3, 12, 29, 41, 50, 56]}'
```

```json
{
  "start_date": "2026-11-01",
  "end_date": "2026-11-30",
  "combination": [3, 12, 29, 41, 50, 56],
  "draws_checked": 66,
  "hits": [
    {
      "game": "Grand Lotto 6/55",
      "draw_date": "2026-11-30",
      "winning_numbers": [50, 49, 4, 9, 20, 37],
      "matched_numbers": [50],
      "match_count": 1
    },
    {
      "game": "Megalotto 6/45",
      "draw_date": "2026-11-30",
      "winning_numbers": [3, 14, 18, 5, 25, 43],
      "matched_numbers": [3],
      "match_count": 1
    },
    {
      "game": "Ultra Lotto 6/58",
      "draw_date": "2026-11-29",
      "winning_numbers": [12, 56, 3, 29, 36, 39],
      "matched_numbers": [3, 12, 29, 56],
      "match_count": 4
    }
  ]
}
```

(The first 3 of 24 hits are shown.)

- `combination` is exactly 6 distinct whole numbers from 1 to 58, in any order. The dates are inclusive and the range is at most `RCAD_LOTTO_MAX_RANGE_DAYS` long. PCSO's search covers 2016 to the current year. Invalid input returns 422.
- `hits` lists the newest draws first, then 6/58 down to 6/42 within a day. `winning_numbers` are in PCSO's order; `matched_numbers` are ascending. `draws_checked` counts the 6-number draws found in the range.
- **Live fetch.** Results are read from pcso.gov.ph on every request. PCSO's bot protection answers plain HTTP clients and headless browsers with 403, so the service drives a visible Chromium window (under Xvfb in Docker). Only an ordinary, unmodified browser is used. A refusal or unreadable page returns 502, and a slow answer returns 504.
- **`results_html` fallback.** If PCSO blocks the service, search on <https://www.pcso.gov.ph/searchlottoresult.aspx> in your own browser, save the page (Ctrl+S, "Webpage, HTML only"), and send its contents as `results_html`. The service then checks that page and does not contact PCSO. Draws outside the requested range are ignored. A page it cannot read returns 422.

## Testing and quality checks

```sh
uv run pytest                                   # all tests
uv run pytest tests/unit                        # fast, no I/O
uv run pytest tests/e2e/test_items_api.py::TestCreateItem::test_valid_item_created
uv run pytest --cov                             # with coverage (fails under 90%)
uv run pytest -m live                           # one real check against pcso.gov.ph (opens a browser window)

uv run ruff check . && uv run ruff format --check .
uv run mypy                                     # strict
uv run lint-imports                             # layer contracts
uv run alembic check                            # models and migrations agree
```

Tests are split into `tests/unit` (domain and use cases against in-memory fakes from `tests/fakes.py`), `tests/integration` (repositories on real SQLite, rolled back after every test) and `tests/e2e` (HTTP through the whole app). Each test gets its own copy of a database that is migrated once per session.

Tests marked `browser` drive headless Chromium against saved PCSO pages in `tests/fixtures/pcso/` (every request is intercepted, so they never reach pcso.gov.ph). They skip if Chromium is not installed. Tests marked `live` are deselected by default.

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
