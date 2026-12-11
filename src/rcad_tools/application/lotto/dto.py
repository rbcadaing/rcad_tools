"""Input command and output views for the lotto check."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Self

from rcad_tools.domain.lotto.draws import DrawHit


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckLottoCommand:
    """A date range and the combination to check against it.

    ``results_html`` is a results page the client saved themselves; when it is
    given, it is checked instead of fetching results live.
    """

    start_date: date
    end_date: date
    combination: Sequence[int]
    results_html: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DrawHitView:
    """One draw the combination matched."""

    game: str
    draw_date: date
    winning_numbers: tuple[int, ...]
    matched_numbers: tuple[int, ...]
    match_count: int

    @classmethod
    def from_hit(cls, hit: DrawHit) -> Self:
        """Project a domain hit into a view."""
        return cls(
            game=hit.draw.game.display_name,
            draw_date=hit.draw.draw_date,
            winning_numbers=hit.draw.numbers,
            matched_numbers=hit.matched_numbers,
            match_count=hit.match_count,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class LottoCheckView:
    """The outcome of one check."""

    start_date: date
    end_date: date
    combination: tuple[int, ...]
    draws_checked: int
    hits: list[DrawHitView]
