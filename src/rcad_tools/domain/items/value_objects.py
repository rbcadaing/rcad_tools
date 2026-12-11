"""Item value objects. Immutable, self-validating."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Final, Self

from rcad_tools.domain.errors import DomainValidationError

NAME_MAX_LENGTH: Final = 100
DESCRIPTION_MAX_LENGTH: Final = 1000
_CENT: Final = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class ItemName:
    """An item's display name: trimmed, 1-100 characters."""

    value: str

    def __post_init__(self) -> None:
        trimmed = self.value.strip()
        if not trimmed:
            raise DomainValidationError("Name must not be blank.", field="name")
        if len(trimmed) > NAME_MAX_LENGTH:
            raise DomainValidationError(
                f"Name must be at most {NAME_MAX_LENGTH} characters.", field="name"
            )
        object.__setattr__(self, "value", trimmed)

    @property
    def normalized(self) -> str:
        """Key used for case-insensitive uniqueness."""
        return self.value.casefold()

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class Money:
    """A non-negative amount with at most two fractional digits."""

    amount: Decimal

    def __post_init__(self) -> None:
        try:
            amount = Decimal(self.amount)
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DomainValidationError("Price must be a number.", field="price") from exc
        if not amount.is_finite():
            raise DomainValidationError("Price must be a finite number.", field="price")
        if amount < 0:
            raise DomainValidationError("Price must not be negative.", field="price")
        if amount != amount.quantize(_CENT):
            raise DomainValidationError("Price must have at most 2 decimal places.", field="price")
        object.__setattr__(self, "amount", amount.quantize(_CENT))

    @classmethod
    def from_cents(cls, cents: int) -> Self:
        """Build from an integer number of minor units."""
        return cls(Decimal(cents) / 100)

    @property
    def cents(self) -> int:
        """Amount in integer minor units."""
        return int(self.amount * 100)


def validate_description(description: str | None) -> str | None:
    """Return ``description`` if valid; at most 1000 characters."""
    if description is not None and len(description) > DESCRIPTION_MAX_LENGTH:
        raise DomainValidationError(
            f"Description must be at most {DESCRIPTION_MAX_LENGTH} characters.",
            field="description",
        )
    return description
