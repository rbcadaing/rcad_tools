"""Smoke test for the per-test rollback fixture."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rcad_tools.infrastructure.persistence.database import create_engine

COUNT = text("SELECT count(*) FROM alembic_version")


async def _count_from_new_connection(database_url: str) -> int:
    observer = create_engine(database_url)
    try:
        async with observer.connect() as conn:
            return int((await conn.execute(COUNT)).scalar_one())
    finally:
        await observer.dispose()


async def test_committed_rows_never_leave_the_test_transaction(
    session_factory: async_sessionmaker[AsyncSession], database_url: str
) -> None:
    baseline = await _count_from_new_connection(database_url)

    async with session_factory() as session:
        await session.execute(text("INSERT INTO alembic_version (version_num) VALUES ('smoke')"))
        await session.commit()
    async with session_factory() as session:
        inside = (await session.execute(COUNT)).scalar_one()

    assert inside == baseline + 1  # visible to the test after commit()
    assert await _count_from_new_connection(database_url) == baseline  # nobody else sees it
