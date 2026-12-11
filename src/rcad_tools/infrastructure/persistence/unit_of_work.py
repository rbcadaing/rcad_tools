"""SQLAlchemy implementation of the UnitOfWork port."""

from types import TracebackType
from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rcad_tools.infrastructure.persistence.items_repository import SqlAlchemyItemRepository


class SqlAlchemyUnitOfWork:
    """One AsyncSession per ``async with`` block; rolls back unless committed."""

    items: SqlAlchemyItemRepository

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._session: AsyncSession | None = None

    async def __aenter__(self) -> Self:
        self._session = self._session_factory()
        self.items = SqlAlchemyItemRepository(self._session)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        session = self._require_session()
        try:
            await session.rollback()  # no-op after a successful commit
        finally:
            await session.close()
            self._session = None

    async def commit(self) -> None:
        """Persist all staged changes atomically."""
        await self._require_session().commit()

    async def rollback(self) -> None:
        """Discard all staged changes."""
        await self._require_session().rollback()

    def _require_session(self) -> AsyncSession:
        if self._session is None:
            msg = "UnitOfWork used outside 'async with'"
            raise RuntimeError(msg)
        return self._session
