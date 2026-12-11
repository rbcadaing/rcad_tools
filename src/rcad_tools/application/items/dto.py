"""Input commands and output views for item use cases."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Self
from uuid import UUID

from rcad_tools.domain.items.entities import Item


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateItemCommand:
    """Data needed to create an item."""

    name: str
    price: Decimal
    description: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class UpdateItemCommand:
    """A partial update; None means "leave unchanged".

    ``description`` can legitimately be set to None, so whether to touch it
    is signalled separately by ``update_description``.
    """

    item_id: UUID
    name: str | None = None
    price: Decimal | None = None
    description: str | None = None
    update_description: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class ItemView:
    """Read model returned by use cases."""

    id: UUID
    name: str
    description: str | None
    price: Decimal
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, item: Item) -> Self:
        """Project a domain entity into a view."""
        return cls(
            id=item.id,
            name=item.name.value,
            description=item.description,
            price=item.price.amount,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ItemPage:
    """One page of items plus the total count."""

    items: list[ItemView]
    total: int
    limit: int
    offset: int
