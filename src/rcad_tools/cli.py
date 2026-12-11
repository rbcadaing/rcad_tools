"""Command-line entry point: ``rcad-tools``."""

import argparse
from collections.abc import Sequence

import uvicorn

from rcad_tools.infrastructure.settings import Settings


def main(argv: Sequence[str] | None = None) -> None:
    """Run the API server with uvicorn."""
    settings = Settings()
    parser = argparse.ArgumentParser(prog="rcad-tools", description="Run the rcad-tools API.")
    parser.add_argument("--host", default=settings.host, help="bind address")
    parser.add_argument("--port", type=int, default=settings.port, help="bind port")
    parser.add_argument("--reload", action="store_true", help="reload on code changes (dev only)")
    args = parser.parse_args(argv)

    uvicorn.run(
        "rcad_tools.main:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_config=None,  # logging is configured by create_app
        access_log=False,  # access logs come from RequestContextMiddleware
        proxy_headers=True,
    )
