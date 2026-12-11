"""SQLAlchemy implementation of the ItemRepository port."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from rcad_tools.domain.items.entities import Item
from rcad_tools.domain.items.errors import ItemNameConflictError
from rcad_tools.domain.items.value_objects import ItemName, Money
from rcad_tools.infrastructure.persistence.models import ItemModel

NAME_UNIQUE_CONSTRAINT = "uq_items_name_normalized"


def to_entity(row: ItemModel) -> Item:
    """Map a row to a domain entity."""
    return Item(
        id=UUID(row.id),
        name=ItemName(row.name),
        description=row.description,
        price=Money.from_cents(row.price_cents),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _apply(item: Item, row: ItemModel) -> None:
    row.name = item.name.value
    row.name_normalized = item.name.normalized
    row.description = item.description
    row.price_cents = item.price.cents
    row.created_at = item.created_at
    row.updated_at = item.updated_at


def _is_name_conflict(error: IntegrityError) -> bool:
    message = str(error.orig)
    return "items.name_normalized" in message or NAME_UNIQUE_CONSTRAINT in message


class SqlAlchemyItemRepository:
    """Item persistence on an AsyncSession owned by the unit of work."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, item_id: UUID) -> Item | None:
        """Return the item with ``item_id``, or None."""
        row = await self._session.get(ItemModel, str(item_id))
        return to_entity(row) if row else None

    async def get_by_name(self, name: ItemName) -> Item | None:
        """Return the item whose name matches case-insensitively, or None."""
        row = await self._session.scalar(
            select(ItemModel).where(ItemModel.name_normalized == name.normalized)
        )
        return to_entity(row) if row else None

    async def list_page(self, *, limit: int, offset: int) -> tuple[Sequence[Item], int]:
        """Return one page ordered by creation time then id, plus the total count."""
        rows = await self._session.scalars(
            select(ItemModel)
            .order_by(ItemModel.created_at, ItemModel.id)
            .limit(limit)
            .offset(offset)
        )
        total = await self._session.scalar(select(func.count()).select_from(ItemModel))
        return [to_entity(row) for row in rows], int(total or 0)

    async def add(self, item: Item) -> None:
        """Stage a new item; the unique index is the final word on names."""
        row = ItemModel(id=str(item.id))
        _apply(item, row)
        self._session.add(row)
        await self._flush(item)

    async def update(self, item: Item) -> None:
        """Stage changes to an existing item."""
        row = await self._session.get_one(ItemModel, str(item.id))
        _apply(item, row)
        await self._flush(item)

    async def delete(self, item: Item) -> None:
        """Stage removal of an item."""
        row = await self._session.get_one(ItemModel, str(item.id))
        await self._session.delete(row)
        await self._session.flush()

    async def _flush(self, item: Item) -> None:
        # Flushing here surfaces constraint violations at the call site, where
        # the conflicting name is known, instead of at commit.
        try:
            await self._session.flush()
        except IntegrityError as error:
            if _is_name_conflict(error):
                raise ItemNameConflictError(item.name.value) from error
            raise
