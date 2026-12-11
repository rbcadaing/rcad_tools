"""Repository port for items."""

from collections.abc import Sequence
from typing import Protocol
from uuid import UUID

from rcad_tools.domain.items.entities import Item
from rcad_tools.domain.items.value_objects import ItemName


class ItemRepository(Protocol):
    """Persistence operations for items. Implemented in infrastructure."""

    async def get(self, item_id: UUID) -> Item | None:
        """Return the item with ``item_id``, or None."""
        ...

    async def get_by_name(self, name: ItemName) -> Item | None:
        """Return the item whose name matches case-insensitively, or None."""
        ...

    async def list_page(self, *, limit: int, offset: int) -> tuple[Sequence[Item], int]:
        """Return one page ordered by creation time then id, plus the total count."""
        ...

    async def add(self, item: Item) -> None:
        """Stage a new item. Raises ItemNameConflictError on a duplicate name."""
        ...

    async def update(self, item: Item) -> None:
        """Stage changes to an existing item. Raises ItemNameConflictError."""
        ...

    async def delete(self, item: Item) -> None:
        """Stage removal of an item."""
        ...
