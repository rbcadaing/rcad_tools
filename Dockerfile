# syntax=docker/dockerfile:1.7
ARG PYTHON_VERSION=3.14
ARG UV_VERSION=0.13.10

FROM ghcr.io/astral-sh/uv:${UV_VERSION} AS uv

# ---- deps: third-party dependencies only, keyed on the lockfile ----
FROM python:${PYTHON_VERSION}-slim AS deps
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app

# Dependencies first, so code changes don't invalidate this layer.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-dev --no-install-project

# ---- builder: add the project itself ----
FROM deps AS builder
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable

# ---- runtime: only the virtualenv and migrations, as an unprivileged user ----
FROM python:${PYTHON_VERSION}-slim AS runtime
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
# Chromium, its system libraries and Xvfb for the lotto check (libatomic1 is
# needed by the Node driver bundled with Playwright, at build and run time). PCSO blocks
# headless browsers, so Chromium runs headed on a virtual display. The deps
# venv is only mounted (not copied), so this ~400 MB layer is rebuilt only when
# the lockfile changes, not on every code change.
RUN --mount=type=bind,from=deps,source=/app/.venv,target=/app/.venv \
    apt-get update \
    && apt-get install -y --no-install-recommends xvfb libatomic1 \
    && /app/.venv/bin/playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/* \
    && chmod -R a+rX "${PLAYWRIGHT_BROWSERS_PATH}"
# Chromium needs a writable home (profile and crash-handler state), so the user gets one.
RUN groupadd --system app \
    && useradd --system --gid app --home-dir /home/app --create-home app \
    && mkdir -p /app/data \
    && chown app:app /app/data
WORKDIR /app

COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
COPY --chmod=0755 docker/entrypoint.sh /usr/local/bin/entrypoint.sh

ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    RCAD_ENVIRONMENT=production \
    RCAD_HOST=0.0.0.0 \
    RCAD_PORT=8000 \
    RCAD_DATABASE_URL=sqlite+aiosqlite:////app/data/app.db

USER app
EXPOSE 8000
VOLUME ["/app/data"]

HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=2)"]

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["rcad-tools"]
