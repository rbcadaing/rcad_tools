"""CheckLottoCombination against a fake results source."""

from datetime import date

import pytest

from rcad_tools.application.lotto.dto import CheckLottoCommand
from rcad_tools.application.lotto.use_cases import CheckLottoCombination
from rcad_tools.domain.errors import DomainValidationError
from rcad_tools.domain.lotto.draws import DrawResult
from rcad_tools.domain.lotto.errors import (
    LottoResultsUnreadableError,
    LottoSourceTimeoutError,
    LottoSourceUnavailableError,
)
from rcad_tools.domain.lotto.games import LottoGame
from rcad_tools.domain.lotto.value_objects import DateRange
from tests.fakes import FakeLottoResultSource, FakeLottoResultsParser

NOV_1 = date(2026, 11, 1)
NOV_30 = date(2026, 11, 30)
COMBO = [44, 3, 8, 15, 22, 40]


def draw(game: LottoGame, day: int, *numbers: int) -> DrawResult:
    return DrawResult(game=game, draw_date=date(2026, 11, day), numbers=numbers)


def command(
    combination: list[int] | None = None,
    start: date = NOV_1,
    end: date = NOV_30,
    results_html: str | None = None,
) -> CheckLottoCommand:
    return CheckLottoCommand(
        start_date=start,
        end_date=end,
        combination=COMBO if combination is None else combination,
        results_html=results_html,
    )


def use_case(
    source: FakeLottoResultSource,
    parser: FakeLottoResultsParser | None = None,
    max_range_days: int = 366,
) -> CheckLottoCombination:
    return CheckLottoCombination(
        source, parser or FakeLottoResultsParser(), max_range_days=max_range_days
    )


async def test_reports_hits_with_game_numbers_and_date() -> None:
    source = FakeLottoResultSource([draw(LottoGame.MEGALOTTO, 20, 3, 11, 19, 27, 38, 44)])

    view = await use_case(source).execute(command())

    assert view.combination == (3, 8, 15, 22, 40, 44)
    assert view.start_date == NOV_1
    assert view.end_date == NOV_30
    assert view.draws_checked == 1
    [hit] = view.hits
    assert hit.game == "Megalotto 6/45"
    assert hit.draw_date == date(2026, 11, 20)
    assert hit.winning_numbers == (3, 11, 19, 27, 38, 44)
    assert hit.matched_numbers == (3, 44)
    assert hit.match_count == 2
    assert source.calls == [DateRange(NOV_1, NOV_30)]


async def test_no_hits_still_counts_draws_checked() -> None:
    source = FakeLottoResultSource(
        [
            draw(LottoGame.LOTTO, 3, 1, 2, 4, 5, 6, 7),
            draw(LottoGame.ULTRA_LOTTO, 4, 50, 51, 52, 53, 54, 55),
        ]
    )

    view = await use_case(source).execute(command())

    assert view.hits == []
    assert view.draws_checked == 2


async def test_hits_ordered_newest_first_then_6_58_down_to_6_42() -> None:
    source = FakeLottoResultSource(
        [
            draw(LottoGame.MEGALOTTO, 18, 3, 10, 11, 12, 13, 14),
            draw(LottoGame.LOTTO, 20, 8, 10, 11, 12, 13, 14),
            draw(LottoGame.GRAND_LOTTO, 18, 22, 10, 11, 12, 13, 14),
        ]
    )

    view = await use_case(source).execute(command())

    assert [(h.draw_date.day, h.game) for h in view.hits] == [
        (20, "Lotto 6/42"),
        (18, "Grand Lotto 6/55"),
        (18, "Megalotto 6/45"),
    ]


async def test_draws_outside_requested_range_are_ignored() -> None:
    """A source that over-returns must not leak draws outside the range into the result."""
    source = FakeLottoResultSource(
        [
            DrawResult(
                game=LottoGame.LOTTO, draw_date=date(2026, 10, 31), numbers=(3, 8, 15, 22, 40, 1)
            ),
            draw(LottoGame.LOTTO, 15, 3, 9, 10, 11, 12, 13),
        ]
    )

    view = await use_case(source).execute(command())

    assert view.draws_checked == 1
    assert [h.draw_date for h in view.hits] == [date(2026, 11, 15)]


@pytest.mark.parametrize(
    ("cmd", "field"),
    [
        (command(combination=[1, 2, 3, 4, 5]), "combination"),
        (command(combination=[1, 1, 2, 3, 4, 5]), "combination"),
        (command(combination=[0, 1, 2, 3, 4, 5]), "combination"),
        (command(start=NOV_30, end=NOV_1), "start_date"),
        (command(start=date(2025, 1, 1), end=NOV_30), "end_date"),
    ],
)
async def test_invalid_input_rejected_before_fetch(cmd: CheckLottoCommand, field: str) -> None:
    source = FakeLottoResultSource()

    with pytest.raises(DomainValidationError) as exc_info:
        await use_case(source).execute(cmd)

    assert exc_info.value.field == field
    assert source.calls == []


async def test_configured_maximum_range_applies() -> None:
    source = FakeLottoResultSource()

    with pytest.raises(DomainValidationError, match="at most 7 days"):
        await use_case(source, max_range_days=7).execute(command())


@pytest.mark.parametrize(
    "error",
    [LottoSourceUnavailableError(), LottoSourceTimeoutError(), LottoResultsUnreadableError()],
)
async def test_source_errors_propagate(error: Exception) -> None:
    source = FakeLottoResultSource(error=error)

    with pytest.raises(type(error)):
        await use_case(source).execute(command())


async def test_supplied_page_is_used_instead_of_live_source() -> None:
    source = FakeLottoResultSource()
    parser = FakeLottoResultsParser([draw(LottoGame.MEGALOTTO, 20, 3, 11, 19, 27, 38, 44)])

    view = await use_case(source, parser).execute(command(results_html="<html>saved</html>"))

    assert source.calls == []
    assert parser.pages == ["<html>saved</html>"]
    assert [h.matched_numbers for h in view.hits] == [(3, 44)]


async def test_supplied_page_draws_outside_range_are_dropped() -> None:
    parser = FakeLottoResultsParser(
        [
            DrawResult(
                game=LottoGame.LOTTO, draw_date=date(2026, 10, 15), numbers=(3, 8, 9, 10, 11, 12)
            ),
            draw(LottoGame.LOTTO, 15, 3, 9, 10, 11, 12, 13),
        ]
    )

    view = await use_case(FakeLottoResultSource(), parser).execute(command(results_html="x"))

    assert view.draws_checked == 1
    assert [h.draw_date for h in view.hits] == [date(2026, 11, 15)]


async def test_unreadable_supplied_page_is_a_validation_error() -> None:
    parser = FakeLottoResultsParser(error=LottoResultsUnreadableError())

    with pytest.raises(DomainValidationError) as exc_info:
        await use_case(FakeLottoResultSource(), parser).execute(command(results_html="x"))

    assert exc_info.value.field == "results_html"


async def test_unreadable_live_page_stays_an_upstream_error() -> None:
    source = FakeLottoResultSource(error=LottoResultsUnreadableError())

    with pytest.raises(LottoResultsUnreadableError):
        await use_case(source).execute(command())


async def test_supplied_page_still_validates_input_first() -> None:
    parser = FakeLottoResultsParser()

    with pytest.raises(DomainValidationError):
        await use_case(FakeLottoResultSource(), parser).execute(
            command(combination=[1, 2, 3], results_html="x")
        )

    assert parser.pages == []
