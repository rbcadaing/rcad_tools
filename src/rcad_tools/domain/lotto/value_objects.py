"""Lotto value objects. Immutable, self-validating."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Final, Self

from rcad_tools.domain.errors import DomainValidationError

COMBINATION_SIZE: Final = 6
MIN_NUMBER: Final = 1
MAX_NUMBER: Final = 58


@dataclass(frozen=True, slots=True)
class Combination:
    """Six distinct numbers from 1 to 58, kept in ascending order."""

    numbers: tuple[int, ...]

    def __post_init__(self) -> None:
        numbers = tuple(self.numbers)
        if len(numbers) != COMBINATION_SIZE:
            raise DomainValidationError(
                f"Combination must have exactly {COMBINATION_SIZE} numbers.",
                field="combination",
            )
        if any(type(n) is not int for n in numbers):
            raise DomainValidationError(
                "Combination numbers must be whole numbers.", field="combination"
            )
        if len(set(numbers)) != COMBINATION_SIZE:
            raise DomainValidationError(
                "Combination numbers must be distinct.", field="combination"
            )
        if any(not MIN_NUMBER <= n <= MAX_NUMBER for n in numbers):
            raise DomainValidationError(
                f"Combination numbers must be between {MIN_NUMBER} and {MAX_NUMBER}.",
                field="combination",
            )
        object.__setattr__(self, "numbers", tuple(sorted(numbers)))

    @classmethod
    def of(cls, numbers: Iterable[int]) -> Self:
        """Build from any iterable of numbers."""
        return cls(tuple(numbers))


@dataclass(frozen=True, slots=True)
class DateRange:
    """An inclusive range of draw dates; start must not be after end."""

    start: date
    end: date

    def __post_init__(self) -> None:
        if self.start > self.end:
            raise DomainValidationError(
                "start_date must not be after end_date.", field="start_date"
            )

    @property
    def days(self) -> int:
        """Number of calendar days covered, counting both ends."""
        return (self.end - self.start).days + 1

    def ensure_at_most(self, max_days: int) -> Self:
        """Return self, or raise if the range covers more than ``max_days`` days."""
        if self.days > max_days:
            raise DomainValidationError(
                f"Date range must cover at most {max_days} days.", field="end_date"
            )
        return self
