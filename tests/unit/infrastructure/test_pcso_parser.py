"""PcsoResultsParser against saved PCSO pages."""

from collections import Counter
from datetime import date

import pytest

from rcad_tools.domain.lotto.draws import DrawResult
from rcad_tools.domain.lotto.errors import LottoResultsUnreadableError
from rcad_tools.domain.lotto.games import LottoGame
from rcad_tools.infrastructure.lotto.pcso_parser import PcsoResultsParser, is_no_results_page
from tests.fixtures.pcso import load

parser = PcsoResultsParser()


def test_mixed_results_keep_only_six_number_games() -> None:
    draws = parser.parse(load("results_mixed_games.html"))

    assert Counter(d.game for d in draws) == {
        LottoGame.ULTRA_LOTTO: 13,
        LottoGame.GRAND_LOTTO: 14,
        LottoGame.SUPERLOTTO: 13,
        LottoGame.MEGALOTTO: 14,
        LottoGame.LOTTO: 12,
    }
    assert all(date(2026, 11, 1) <= d.draw_date <= date(2026, 11, 30) for d in draws)


def test_rows_parse_numbers_in_pcso_order_and_dates() -> None:
    draws = parser.parse(load("results_mixed_games.html"))

    assert draws[0] == DrawResult(
        game=LottoGame.GRAND_LOTTO, draw_date=date(2026, 11, 30), numbers=(50, 49, 4, 9, 20, 37)
    )
    assert (
        DrawResult(
            game=LottoGame.ULTRA_LOTTO,
            draw_date=date(2026, 11, 29),
            numbers=(12, 56, 3, 29, 36, 39),
        )
        in draws
    )


def test_empty_search_returns_no_draws() -> None:
    html = load("results_empty.html")

    assert parser.parse(html) == []
    assert is_no_results_page(html)


def test_results_page_is_not_a_no_results_page() -> None:
    assert not is_no_results_page(load("results_mixed_games.html"))


def test_search_form_page_parses_its_default_table() -> None:
    """Before a search, PCSO already shows recent draws in the same table."""
    draws = parser.parse(load("search_form.html"))

    assert len(draws) == 7
    assert max(d.draw_date for d in draws) == date(2026, 12, 10)


@pytest.mark.parametrize(
    "html",
    [
        load("access_denied.html"),
        load("results_malformed_row.html"),
        "<html><body><p>Hello</p></body></html>",
        "",
        '<table id="cphContainer_cpContent_GridView1"></table>',
        '<table id="cphContainer_cpContent_GridView1"><tr><th>GAME</th></tr></table>',
        '<table id="cphContainer_cpContent_GridView1"><tr><th>LOTTO GAME</th>'
        "<th>COMBINATIONS</th><th>DRAW DATE</th></tr>"
        "<tr><td>Lotto 6/42</td><td>01-02-03-04-05-06</td></tr></table>",
        '<table id="cphContainer_cpContent_GridView1"><tr><th>LOTTO GAME</th>'
        "<th>COMBINATIONS</th><th>DRAW DATE</th></tr>"
        "<tr><td>Lotto 6/42</td><td>01-02-03-04-05-06</td><td>2026-11-30</td></tr></table>",
    ],
    ids=[
        "access-denied",
        "malformed-row",
        "unrelated-page",
        "empty-string",
        "table-without-rows",
        "missing-columns",
        "short-row",
        "bad-date",
    ],
)
def test_unreadable_pages_fail_closed(html: str) -> None:
    with pytest.raises(LottoResultsUnreadableError):
        parser.parse(html)


def test_bad_digit_game_rows_are_ignored() -> None:
    html = (
        '<table id="cphContainer_cpContent_GridView1"><tr><th>LOTTO GAME</th>'
        "<th>COMBINATIONS</th><th>DRAW DATE</th></tr>"
        "<tr><td>4D Lotto</td><td>not numbers</td><td>??</td></tr>"
        "<tr><td>Lotto 6/42</td><td>01-02-03-04-05-06</td><td>11/3/2026</td></tr>"
        "<tr></tr></table>"
    )

    assert parser.parse(html) == [
        DrawResult(game=LottoGame.LOTTO, draw_date=date(2026, 11, 3), numbers=(1, 2, 3, 4, 5, 6))
    ]
