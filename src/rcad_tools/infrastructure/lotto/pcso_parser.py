"""Parse the PCSO lotto results page into draws.

The page lists results in one table (``#cphContainer_cpContent_GridView1``)
with the columns LOTTO GAME, COMBINATIONS (``07-20-31-41-44-52``), DRAW DATE
(``M/D/YYYY``), JACKPOT (PHP) and WINNERS. An empty search has no table and the
status label reads "Data is unavailable."
"""

from collections.abc import Sequence
from datetime import date
from typing import Final

from bs4 import BeautifulSoup, Tag

from rcad_tools.domain.lotto.draws import DrawResult
from rcad_tools.domain.lotto.errors import LottoResultsUnreadableError
from rcad_tools.domain.lotto.games import LottoGame

RESULTS_TABLE_ID: Final = "cphContainer_cpContent_GridView1"
STATUS_LABEL_ID: Final = "cphContainer_cpContent_lblError"
NO_RESULTS_TEXT: Final = "data is unavailable"

_GAME_HEADER: Final = "LOTTO GAME"
_NUMBERS_HEADER: Final = "COMBINATIONS"
_DATE_HEADER: Final = "DRAW DATE"


class PcsoResultsParser:
    """Reads in-scope 6-number draws from a PCSO results page."""

    def parse(self, html: str) -> Sequence[DrawResult]:
        """Return the 6-number draws on the page; other games are skipped.

        Raises:
            LottoResultsUnreadableError: no results table and no "no results"
                message, missing columns, or an in-scope row that cannot be parsed.
        """
        soup = BeautifulSoup(html, "html.parser")
        table = soup.find("table", id=RESULTS_TABLE_ID)
        if not isinstance(table, Tag):
            if _says_no_results(soup):
                return []
            raise LottoResultsUnreadableError
        rows = table.find_all("tr")
        if not rows:
            raise LottoResultsUnreadableError
        game_col, numbers_col, date_col = _column_indexes(rows[0])
        draws: list[DrawResult] = []
        for row in rows[1:]:
            cells = [cell.get_text(strip=True) for cell in row.find_all("td")]
            if not cells:
                continue
            if len(cells) <= max(game_col, numbers_col, date_col):
                raise LottoResultsUnreadableError
            game = LottoGame.from_pcso_name(cells[game_col])
            if game is None:
                continue
            draws.append(_draw(game, cells[numbers_col], cells[date_col]))
        return draws


def is_no_results_page(html: str) -> bool:
    """True when the page is PCSO's "no results" answer to a search."""
    soup = BeautifulSoup(html, "html.parser")
    return soup.find("table", id=RESULTS_TABLE_ID) is None and _says_no_results(soup)


def _says_no_results(soup: BeautifulSoup) -> bool:
    label = soup.find(id=STATUS_LABEL_ID)
    return label is not None and NO_RESULTS_TEXT in label.get_text(strip=True).casefold()


def _column_indexes(header_row: Tag) -> tuple[int, int, int]:
    headers = [cell.get_text(strip=True).upper() for cell in header_row.find_all(["th", "td"])]
    try:
        return (
            headers.index(_GAME_HEADER),
            headers.index(_NUMBERS_HEADER),
            headers.index(_DATE_HEADER),
        )
    except ValueError as exc:
        raise LottoResultsUnreadableError from exc


def _draw(game: LottoGame, numbers_text: str, date_text: str) -> DrawResult:
    try:
        numbers = tuple(int(part) for part in numbers_text.split("-"))
        month, day, year = (int(part) for part in date_text.split("/"))
        return DrawResult(game=game, draw_date=date(year, month, day), numbers=numbers)
    except ValueError as exc:
        raise LottoResultsUnreadableError from exc
