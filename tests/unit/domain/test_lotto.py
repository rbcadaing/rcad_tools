"""Lotto domain: games, combinations, date ranges, draws and matching."""

from datetime import date

import pytest

from rcad_tools.domain.errors import DomainValidationError
from rcad_tools.domain.lotto.draws import DrawResult, hit_order, match
from rcad_tools.domain.lotto.games import LottoGame
from rcad_tools.domain.lotto.value_objects import Combination, DateRange


def draw(game: LottoGame, day: date, *numbers: int) -> DrawResult:
    return DrawResult(game=game, draw_date=day, numbers=numbers)


class TestLottoGame:
    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Ultra Lotto 6/58", LottoGame.ULTRA_LOTTO),
            ("Grand Lotto 6/55", LottoGame.GRAND_LOTTO),
            ("Superlotto 6/49", LottoGame.SUPERLOTTO),
            ("SuperLotto 6/49", LottoGame.SUPERLOTTO),
            ("Megalotto 6 / 45", LottoGame.MEGALOTTO),
            ("MEGA LOTTO 6/45", LottoGame.MEGALOTTO),
            ("Lotto 6/42", LottoGame.LOTTO),
        ],
    )
    def test_pcso_name_variants_resolve(self, name: str, expected: LottoGame) -> None:
        assert LottoGame.from_pcso_name(name) is expected

    @pytest.mark.parametrize(
        "name", ["6D Lotto", "4D Lotto", "3D Lotto 2PM", "2D Lotto 9PM", "Lotto 6/99", ""]
    )
    def test_out_of_scope_games_do_not_resolve(self, name: str) -> None:
        assert LottoGame.from_pcso_name(name) is None

    def test_display_name_and_range(self) -> None:
        assert LottoGame.ULTRA_LOTTO.display_name == "Ultra Lotto 6/58"
        assert LottoGame.LOTTO.max_number == 42


class TestCombination:
    def test_numbers_are_sorted(self) -> None:
        assert Combination.of([44, 3, 8, 15, 22, 40]).numbers == (3, 8, 15, 22, 40, 44)

    @pytest.mark.parametrize(
        ("numbers", "message"),
        [
            ([1, 2, 3, 4, 5], "exactly 6"),
            ([1, 2, 3, 4, 5, 6, 7], "exactly 6"),
            ([1, 1, 2, 3, 4, 5], "distinct"),
            ([0, 1, 2, 3, 4, 5], "between 1 and 58"),
            ([1, 2, 3, 4, 5, 59], "between 1 and 58"),
            ([1, 2, 3, 4, 5, True], "whole numbers"),
        ],
    )
    def test_invalid_combinations_rejected(self, numbers: list[int], message: str) -> None:
        with pytest.raises(DomainValidationError, match=message) as exc_info:
            Combination.of(numbers)
        assert exc_info.value.field == "combination"

    def test_extremes_allowed(self) -> None:
        assert Combination.of([1, 2, 3, 4, 5, 58]).numbers[-1] == 58


class TestDateRange:
    def test_reversed_range_rejected_on_start_date(self) -> None:
        with pytest.raises(DomainValidationError) as exc_info:
            DateRange(date(2026, 12, 1), date(2026, 11, 1))
        assert exc_info.value.field == "start_date"

    def test_single_day_range_covers_one_day(self) -> None:
        assert DateRange(date(2026, 11, 5), date(2026, 11, 5)).days == 1

    def test_span_at_limit_allowed(self) -> None:
        span = DateRange(date(2026, 1, 1), date(2026, 12, 31))
        assert span.ensure_at_most(365) is span

    def test_span_over_limit_states_maximum(self) -> None:
        with pytest.raises(DomainValidationError, match="at most 366 days") as exc_info:
            DateRange(date(2025, 1, 1), date(2026, 2, 4)).ensure_at_most(366)
        assert exc_info.value.field == "end_date"


class TestDrawResult:
    @pytest.mark.parametrize(
        ("numbers", "message"),
        [
            ((1, 2, 3, 4, 5), "has 6 numbers"),
            ((1, 1, 2, 3, 4, 5), "distinct"),
            ((1, 2, 3, 4, 5, 43), "must be 1-42"),
        ],
    )
    def test_impossible_draws_rejected(self, numbers: tuple[int, ...], message: str) -> None:
        with pytest.raises(ValueError, match=message):
            draw(LottoGame.LOTTO, date(2026, 11, 1), *numbers)


class TestMatch:
    def test_partial_match(self) -> None:
        megalotto = draw(LottoGame.MEGALOTTO, date(2026, 11, 20), 3, 11, 19, 27, 38, 44)

        hit = match(Combination.of([44, 3, 8, 15, 22, 40]), megalotto)

        assert hit is not None
        assert hit.matched_numbers == (3, 44)
        assert hit.match_count == 2
        assert hit.draw is megalotto

    def test_no_shared_numbers_is_not_a_hit(self) -> None:
        lotto = draw(LottoGame.LOTTO, date(2026, 11, 20), 1, 2, 3, 4, 5, 6)
        assert match(Combination.of([10, 20, 30, 40, 41, 42]), lotto) is None

    def test_numbers_above_game_range_never_match(self) -> None:
        lotto = draw(LottoGame.LOTTO, date(2026, 11, 20), 7, 14, 21, 28, 35, 42)

        hit = match(Combination.of([50, 51, 52, 53, 54, 7]), lotto)

        assert hit is not None
        assert hit.matched_numbers == (7,)

    def test_order_does_not_affect_matching(self) -> None:
        forward = draw(LottoGame.GRAND_LOTTO, date(2026, 11, 18), 5, 9, 13, 21, 34, 55)
        backward = draw(LottoGame.GRAND_LOTTO, date(2026, 11, 18), 55, 34, 21, 13, 9, 5)
        combo_a = Combination.of([55, 5, 1, 2, 3, 4])
        combo_b = Combination.of([4, 3, 2, 1, 5, 55])

        hits = [match(c, d) for c in (combo_a, combo_b) for d in (forward, backward)]

        assert {h.matched_numbers for h in hits if h is not None} == {(5, 55)}
        assert all(h is not None for h in hits)

    def test_full_match(self) -> None:
        ultra = draw(LottoGame.ULTRA_LOTTO, date(2026, 11, 1), 58, 1, 2, 3, 4, 5)
        hit = match(Combination.of([1, 2, 3, 4, 5, 58]), ultra)
        assert hit is not None
        assert hit.match_count == 6


def test_hit_order_newest_first_then_game_rank() -> None:
    combo = Combination.of([1, 2, 3, 4, 5, 6])
    grand = draw(LottoGame.GRAND_LOTTO, date(2026, 11, 18), 1, 10, 20, 30, 40, 50)
    mega = draw(LottoGame.MEGALOTTO, date(2026, 11, 18), 2, 10, 20, 30, 40, 45)
    lotto = draw(LottoGame.LOTTO, date(2026, 11, 20), 3, 10, 20, 30, 40, 42)
    hits = [h for d in (mega, lotto, grand) if (h := match(combo, d)) is not None]

    ordered = sorted(hits, key=hit_order)

    assert [h.draw for h in ordered] == [lotto, grand, mega]
