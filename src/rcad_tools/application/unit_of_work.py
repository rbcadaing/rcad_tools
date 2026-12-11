"""Unit-of-work port: one transactional boundary per use case."""

from types import TracebackType
from typing import Protocol, Self

from rcad_tools.domain.items.repository import ItemRepository


class UnitOfWork(Protocol):
    """Groups repository changes into one atomic commit.

    Use as ``async with uow:``. Leaving the block without ``commit()``
    discards every staged change.
    """

    @property
    def items(self) -> ItemRepository:
        """Item repository bound to this unit of work's transaction."""
        ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None: ...

    async def commit(self) -> None:
        """Persist all staged changes atomically."""
        ...

    async def rollback(self) -> None:
        """Discard all staged changes."""
        ...
