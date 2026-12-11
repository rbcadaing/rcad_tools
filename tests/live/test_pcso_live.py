"""One real check against pcso.gov.ph, to catch layout or bot-protection changes.

Deselected by default. Run by hand with ``uv run pytest -m live``. It opens a
visible Chromium window, because PCSO blocks headless browsers.
"""

from datetime import datetime, timedelta, timezone

import pytest

from rcad_tools.domain.lotto.games import LottoGame
from rcad_tools.domain.lotto.value_objects import DateRange
from rcad_tools.infrastructure.lotto.browser import PlaywrightBrowserManager
from rcad_tools.infrastructure.lotto.pcso_parser import PcsoResultsParser
from rcad_tools.infrastructure.lotto.pcso_source import PcsoResultSource
from rcad_tools.infrastructure.settings import Settings

pytestmark = [pytest.mark.live, pytest.mark.browser]

MANILA = timezone(timedelta(hours=8))  # PCSO draw dates are Philippine time (no DST)


def previous_month() -> DateRange:
    end = datetime.now(MANILA).date().replace(day=1) - timedelta(days=1)
    return DateRange(end.replace(day=1), end)


async def test_previous_month_has_draws_for_every_game() -> None:
    settings = Settings(_env_file=None)
    manager = PlaywrightBrowserManager(headless=False, max_concurrency=1)
    source = PcsoResultSource(
        manager,
        PcsoResultsParser(),
        url=settings.pcso_url,
        timeout_seconds=settings.pcso_timeout_seconds,
    )
    month = previous_month()

    try:
        draws = await source.fetch(month)
    finally:
        await manager.aclose()

    assert {d.game for d in draws} == set(LottoGame)
    assert all(month.start <= d.draw_date <= month.end for d in draws)
