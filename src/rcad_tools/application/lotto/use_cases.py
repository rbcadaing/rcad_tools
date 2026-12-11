"""Lotto use cases."""

from collections.abc import Sequence

from rcad_tools.application.lotto.dto import CheckLottoCommand, DrawHitView, LottoCheckView
from rcad_tools.domain.errors import DomainValidationError
from rcad_tools.domain.lotto.draws import DrawResult, hit_order, match
from rcad_tools.domain.lotto.errors import LottoResultsUnreadableError
from rcad_tools.domain.lotto.source import LottoResultSource, LottoResultsParser
from rcad_tools.domain.lotto.value_objects import Combination, DateRange


class CheckLottoCombination:
    """Check one combination against every 6-number draw in a date range."""

    def __init__(
        self, source: LottoResultSource, parser: LottoResultsParser, *, max_range_days: int
    ) -> None:
        self._source = source
        self._parser = parser
        self._max_range_days = max_range_days

    async def execute(self, command: CheckLottoCommand) -> LottoCheckView:
        """Validate the input, get the draws, and return the draws that matched.

        Input is validated before the source is contacted. Draws come from the
        supplied results page when there is one, otherwise from the live source.
        """
        combination = Combination.of(command.combination)
        date_range = DateRange(command.start_date, command.end_date).ensure_at_most(
            self._max_range_days
        )
        draws = [
            draw
            for draw in await self._draws(command, date_range)
            if date_range.start <= draw.draw_date <= date_range.end
        ]
        hits = sorted(
            (hit for draw in draws if (hit := match(combination, draw)) is not None),
            key=hit_order,
        )
        return LottoCheckView(
            start_date=date_range.start,
            end_date=date_range.end,
            combination=combination.numbers,
            draws_checked=len(draws),
            hits=[DrawHitView.from_hit(hit) for hit in hits],
        )

    async def _draws(
        self, command: CheckLottoCommand, date_range: DateRange
    ) -> Sequence[DrawResult]:
        if command.results_html is None:
            return await self._source.fetch(date_range)
        try:
            return self._parser.parse(command.results_html)
        except LottoResultsUnreadableError as exc:
            raise DomainValidationError(
                "results_html is not a readable PCSO lotto results page.", field="results_html"
            ) from exc
