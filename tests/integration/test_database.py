from datetime import UTC
from pathlib import Path

from sqlalchemy import text

from rcad_tools.infrastructure.clock import SystemClock
from rcad_tools.infrastructure.persistence.database import (
    SQLITE_BUSY_TIMEOUT_MS,
    create_engine,
    ping,
)


async def test_sqlite_pragmas_applied_on_connect(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite+aiosqlite:///{(tmp_path / 'nested' / 'p.db').as_posix()}")
    try:
        async with engine.connect() as conn:
            foreign_keys = (await conn.execute(text("PRAGMA foreign_keys"))).scalar_one()
            journal_mode = (await conn.execute(text("PRAGMA journal_mode"))).scalar_one()
            busy_timeout = (await conn.execute(text("PRAGMA busy_timeout"))).scalar_one()
    finally:
        await engine.dispose()

    assert foreign_keys == 1
    assert journal_mode == "wal"
    assert busy_timeout == SQLITE_BUSY_TIMEOUT_MS
    assert (tmp_path / "nested").is_dir()


async def test_ping_reports_availability(tmp_path: Path) -> None:
    healthy = create_engine(f"sqlite+aiosqlite:///{(tmp_path / 'ok.db').as_posix()}")
    # A directory cannot be opened as a database file.
    broken = create_engine(f"sqlite+aiosqlite:///{tmp_path.as_posix()}")
    try:
        assert await ping(healthy) is True
        assert await ping(broken) is False
    finally:
        await healthy.dispose()
        await broken.dispose()


def test_system_clock_is_utc_aware() -> None:
    assert SystemClock().now().tzinfo is UTC
