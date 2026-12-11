"""Draw results and matching a combination against them."""

from dataclasses import dataclass
from datetime import date

from rcad_tools.domain.lotto.games import LottoGame
from rcad_tools.domain.lotto.value_objects import COMBINATION_SIZE, Combination


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawResult:
    """One official draw: its game, date, and winning numbers in PCSO's order.

    Raises ``ValueError`` for numbers the game cannot draw. That signals bad
    upstream data, not bad client input, so it is not a domain validation error.
    """

    game: LottoGame
    draw_date: date
    numbers: tuple[int, ...]

    def __post_init__(self) -> None:
        if len(self.numbers) != COMBINATION_SIZE:
            msg = f"A {self.game.display_name} draw has {COMBINATION_SIZE} numbers."
            raise ValueError(msg)
        if len(set(self.numbers)) != COMBINATION_SIZE:
            msg = "Draw numbers must be distinct."
            raise ValueError(msg)
        if any(not 1 <= n <= self.game.max_number for n in self.numbers):
            msg = f"{self.game.display_name} numbers must be 1-{self.game.max_number}."
            raise ValueError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawHit:
    """A draw that shares at least one number with the checked combination."""

    draw: DrawResult
    matched_numbers: tuple[int, ...]

    @property
    def match_count(self) -> int:
        """How many numbers matched."""
        return len(self.matched_numbers)


def match(combination: Combination, draw: DrawResult) -> DrawHit | None:
    """Return the hit for ``draw``, or None when no number is shared."""
    matched = tuple(sorted(set(combination.numbers) & set(draw.numbers)))
    if not matched:
        return None
    return DrawHit(draw=draw, matched_numbers=matched)


def hit_order(hit: DrawHit) -> tuple[int, int]:
    """Sort key: newest draw date first, then 6/58 down to 6/42."""
    return (-hit.draw.draw_date.toordinal(), -hit.draw.game.max_number)
