"""In-memory test doubles for application-layer ports."""

import copy
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from types import TracebackType
from typing import Self
from uuid import UUID

from rcad_tools.domain.items.entities import Item
from rcad_tools.domain.items.errors import ItemNameConflictError
from rcad_tools.domain.items.value_objects import ItemName
from rcad_tools.domain.lotto.draws import DrawResult
from rcad_tools.domain.lotto.value_objects import DateRange


class FixedClock:
    """Clock that only moves when told to."""

    def __init__(self, start: datetime | None = None) -> None:
        self.current = start or datetime(2026, 1, 1, tzinfo=UTC)

    def now(self) -> datetime:
        return self.current

    def advance(self, seconds: float = 1) -> None:
        self.current += timedelta(seconds=seconds)


class InMemoryItemRepository:
    """Dictionary-backed repository; stores copies like a real database would."""

    def __init__(self, items: dict[UUID, Item]) -> None:
        self._items = items

    async def get(self, item_id: UUID) -> Item | None:
        item = self._items.get(item_id)
        return copy.deepcopy(item) if item else None

    async def get_by_name(self, name: ItemName) -> Item | None:
        for item in self._items.values():
            if item.name.normalized == name.normalized:
                return copy.deepcopy(item)
        return None

    async def list_page(self, *, limit: int, offset: int) -> tuple[Sequence[Item], int]:
        ordered = sorted(self._items.values(), key=lambda i: (i.created_at, str(i.id)))
        return [copy.deepcopy(i) for i in ordered[offset : offset + limit]], len(ordered)

    async def add(self, item: Item) -> None:
        self._ensure_unique(item)
        self._items[item.id] = copy.deepcopy(item)

    async def update(self, item: Item) -> None:
        self._ensure_unique(item)
        self._items[item.id] = copy.deepcopy(item)

    async def delete(self, item: Item) -> None:
        del self._items[item.id]

    def _ensure_unique(self, item: Item) -> None:
        for other in self._items.values():
            if other.id != item.id and other.name.normalized == item.name.normalized:
                raise ItemNameConflictError(item.name.value)


class FakeUnitOfWork:
    """Stages changes in a working copy; only commit() publishes them."""

    def __init__(self) -> None:
        self.committed: dict[UUID, Item] = {}
        self.commits = 0
        self.items = InMemoryItemRepository({})

    async def __aenter__(self) -> Self:
        self.items = InMemoryItemRepository(copy.deepcopy(self.committed))
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.rollback()

    async def commit(self) -> None:
        self.committed = copy.deepcopy(self.items._items)
        self.commits += 1

    async def rollback(self) -> None:
        self.items = InMemoryItemRepository(copy.deepcopy(self.committed))


class FakeLottoResultSource:
    """Returns canned draws (or raises a canned error) and records every fetch."""

    def __init__(self, draws: Sequence[DrawResult] = (), *, error: Exception | None = None) -> None:
        self.draws = list(draws)
        self.error = error
        self.calls: list[DateRange] = []

    async def fetch(self, date_range: DateRange) -> Sequence[DrawResult]:
        self.calls.append(date_range)
        if self.error is not None:
            raise self.error
        return list(self.draws)


class FakeLottoResultsParser:
    """Returns canned draws for any page (or raises a canned error) and records each page."""

    def __init__(self, draws: Sequence[DrawResult] = (), *, error: Exception | None = None) -> None:
        self.draws = list(draws)
        self.error = error
        self.pages: list[str] = []

    def parse(self, html: str) -> Sequence[DrawResult]:
        self.pages.append(html)
        if self.error is not None:
            raise self.error
        return list(self.draws)
