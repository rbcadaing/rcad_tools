"""The Item aggregate root."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from rcad_tools.domain.items.value_objects import ItemName, Money, validate_description


@dataclass(slots=True, kw_only=True)
class Item:
    """A catalog item. Mutate only through methods so invariants hold."""

    id: uuid.UUID
    name: ItemName
    description: str | None
    price: Money
    created_at: datetime
    updated_at: datetime

    @classmethod
    def create(
        cls, *, name: ItemName, price: Money, description: str | None, now: datetime
    ) -> Item:
        """Create a new item with a time-ordered id."""
        return cls(
            id=uuid.uuid7(),
            name=name,
            description=validate_description(description),
            price=price,
            created_at=now,
            updated_at=now,
        )

    def rename(self, name: ItemName, *, now: datetime) -> None:
        """Change the display name."""
        self.name = name
        self.updated_at = now

    def reprice(self, price: Money, *, now: datetime) -> None:
        """Change the price."""
        self.price = price
        self.updated_at = now

    def describe(self, description: str | None, *, now: datetime) -> None:
        """Replace (or clear, with None) the description."""
        self.description = validate_description(description)
        self.updated_at = now
