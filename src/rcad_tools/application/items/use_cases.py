"""Item use cases. Each class performs one application action."""

from typing import Final
from uuid import UUID

from rcad_tools.application.items.dto import (
    CreateItemCommand,
    ItemPage,
    ItemView,
    UpdateItemCommand,
)
from rcad_tools.application.unit_of_work import UnitOfWork
from rcad_tools.domain.clock import Clock
from rcad_tools.domain.errors import DomainValidationError
from rcad_tools.domain.items.entities import Item
from rcad_tools.domain.items.errors import ItemNameConflictError, ItemNotFoundError
from rcad_tools.domain.items.repository import ItemRepository
from rcad_tools.domain.items.value_objects import ItemName, Money

MAX_PAGE_SIZE: Final = 100


async def _get_or_raise(items: ItemRepository, item_id: UUID) -> Item:
    item = await items.get(item_id)
    if item is None:
        raise ItemNotFoundError(item_id)
    return item


class CreateItem:
    """Create an item with a unique name."""

    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def execute(self, command: CreateItemCommand) -> ItemView:
        """Validate, check uniqueness, persist, and return the new item."""
        name = ItemName(command.name)
        price = Money(command.price)
        async with self._uow as uow:
            if await uow.items.get_by_name(name) is not None:
                raise ItemNameConflictError(name.value)
            item = Item.create(
                name=name, price=price, description=command.description, now=self._clock.now()
            )
            await uow.items.add(item)
            await uow.commit()
        return ItemView.from_entity(item)


class GetItem:
    """Fetch one item by id."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def execute(self, item_id: UUID) -> ItemView:
        """Return the item or raise ItemNotFoundError."""
        async with self._uow as uow:
            return ItemView.from_entity(await _get_or_raise(uow.items, item_id))


class ListItems:
    """Page through items in creation order."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def execute(self, *, limit: int, offset: int) -> ItemPage:
        """Return one page of items and the total count."""
        if not 1 <= limit <= MAX_PAGE_SIZE:
            raise DomainValidationError(
                f"limit must be between 1 and {MAX_PAGE_SIZE}.", field="limit"
            )
        if offset < 0:
            raise DomainValidationError("offset must not be negative.", field="offset")
        async with self._uow as uow:
            items, total = await uow.items.list_page(limit=limit, offset=offset)
        return ItemPage(
            items=[ItemView.from_entity(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )


class UpdateItem:
    """Apply a partial update under the same rules as creation."""

    def __init__(self, uow: UnitOfWork, clock: Clock) -> None:
        self._uow = uow
        self._clock = clock

    async def execute(self, command: UpdateItemCommand) -> ItemView:
        """Update the supplied fields and return the item."""
        name = ItemName(command.name) if command.name is not None else None
        price = Money(command.price) if command.price is not None else None
        async with self._uow as uow:
            item = await _get_or_raise(uow.items, command.item_id)
            now = self._clock.now()
            if name is not None:
                holder = await uow.items.get_by_name(name)
                if holder is not None and holder.id != item.id:
                    raise ItemNameConflictError(name.value)
                item.rename(name, now=now)
            if price is not None:
                item.reprice(price, now=now)
            if command.update_description:
                item.describe(command.description, now=now)
            await uow.items.update(item)
            await uow.commit()
        return ItemView.from_entity(item)


class DeleteItem:
    """Remove an item."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    async def execute(self, item_id: UUID) -> None:
        """Delete the item or raise ItemNotFoundError."""
        async with self._uow as uow:
            await uow.items.delete(await _get_or_raise(uow.items, item_id))
            await uow.commit()
