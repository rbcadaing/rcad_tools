"""Port for reading official draw results."""

from collections.abc import Sequence
from typing import Protocol

from rcad_tools.domain.lotto.draws import DrawResult
from rcad_tools.domain.lotto.value_objects import DateRange


class LottoResultSource(Protocol):
    """Reads draw results for a date range from wherever they are published."""

    async def fetch(self, date_range: DateRange) -> Sequence[DrawResult]:
        """Return every in-scope 6-number draw held within ``date_range``.

        Raises:
            LottoSourceUnavailableError: the source refused or failed the request.
            LottoSourceTimeoutError: the source did not answer in time.
            LottoResultsUnreadableError: the source answered with unrecognisable content.
            DomainValidationError: the range lies outside what the source can search.
        """
        ...


class LottoResultsParser(Protocol):
    """Reads draw results out of a results page."""

    def parse(self, html: str) -> Sequence[DrawResult]:
        """Return every in-scope 6-number draw listed in ``html``.

        Raises:
            LottoResultsUnreadableError: ``html`` has no recognisable results,
                or an in-scope row that cannot be parsed.
        """
        ...
