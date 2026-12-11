"""Fetch draw results by driving the PCSO search form in a real browser.

PCSO's bot protection answers plain HTTP clients and headless browsers with
403 "Access Denied", so this runs Chromium (headed by default) and submits the
ASP.NET form the way a person would. It does not try to disguise the browser.
"""

import asyncio
import time
from collections.abc import Sequence
from datetime import date
from typing import Final

import structlog
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page, Response
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from rcad_tools.domain.errors import DomainValidationError
from rcad_tools.domain.lotto.draws import DrawResult
from rcad_tools.domain.lotto.errors import (
    LottoResultsUnreadableError,
    LottoSourceTimeoutError,
    LottoSourceUnavailableError,
)
from rcad_tools.domain.lotto.source import LottoResultsParser
from rcad_tools.domain.lotto.value_objects import DateRange
from rcad_tools.infrastructure.lotto.browser import PlaywrightBrowserManager

_PREFIX: Final = "#cphContainer_cpContent_"
START_MONTH: Final = f"{_PREFIX}ddlStartMonth"
START_DAY: Final = f"{_PREFIX}ddlStartDate"
START_YEAR: Final = f"{_PREFIX}ddlStartYear"
END_MONTH: Final = f"{_PREFIX}ddlEndMonth"
END_DAY: Final = f"{_PREFIX}ddlEndDay"
END_YEAR: Final = f"{_PREFIX}ddlEndYear"
GAME: Final = f"{_PREFIX}ddlSelectGame"
SEARCH_BUTTON: Final = f"{_PREFIX}btnSearch"
ALL_GAMES: Final = "0"
# The month dropdowns use English names as values; strftime("%B") is locale-dependent.
MONTH_NAMES: Final = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)  # fmt: skip
_ACCESS_DENIED: Final = "access denied"
_HTTP_ERROR_FROM: Final = 400

logger = structlog.get_logger(__name__)


class PcsoResultSource:
    """``LottoResultSource`` backed by the live PCSO search page."""

    def __init__(
        self,
        browser: PlaywrightBrowserManager,
        parser: LottoResultsParser,
        *,
        url: str,
        timeout_seconds: float,
    ) -> None:
        self._browser = browser
        self._parser = parser
        self._url = url
        self._timeout_seconds = timeout_seconds

    async def fetch(self, date_range: DateRange) -> Sequence[DrawResult]:
        """Search "All Games" over ``date_range`` and parse the results page."""
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._timeout_seconds), self._browser.page() as page:
                page.set_default_timeout(self._timeout_seconds * 1000)
                html = await self._search(page, date_range)
        except (TimeoutError, PlaywrightTimeoutError) as exc:
            logger.warning("pcso_fetch_timeout", timeout_seconds=self._timeout_seconds)
            raise LottoSourceTimeoutError from exc
        except PlaywrightError as exc:
            logger.warning("pcso_fetch_failed", error=type(exc).__name__, message=exc.message)
            raise LottoSourceUnavailableError from exc
        try:
            draws = await asyncio.to_thread(self._parser.parse, html)
        except LottoResultsUnreadableError:
            logger.warning("pcso_results_unreadable", page_length=len(html))
            raise
        logger.info(
            "pcso_fetch",
            start_date=date_range.start.isoformat(),
            end_date=date_range.end.isoformat(),
            draws=len(draws),
            duration_ms=round((time.perf_counter() - started) * 1000),
        )
        return draws

    async def _search(self, page: Page, date_range: DateRange) -> str:
        await _ensure_allowed(page, await page.goto(self._url, wait_until="domcontentloaded"))
        if await page.locator(SEARCH_BUTTON).count() == 0:
            logger.warning("pcso_form_missing", title=await page.title())
            raise LottoResultsUnreadableError
        years = set(
            await page.eval_on_selector_all(f"{START_YEAR} option", "els => els.map(e => e.value)")
        )
        _ensure_year_offered(date_range.start, years, "start_date")
        _ensure_year_offered(date_range.end, years, "end_date")
        await _select_date(page, date_range.start, START_MONTH, START_DAY, START_YEAR)
        await _select_date(page, date_range.end, END_MONTH, END_DAY, END_YEAR)
        await page.select_option(GAME, ALL_GAMES)
        async with page.expect_navigation(wait_until="domcontentloaded") as navigation:
            await page.click(SEARCH_BUTTON)
        await _ensure_allowed(page, await navigation.value)
        return await page.content()


async def _ensure_allowed(page: Page, response: Response | None) -> None:
    """Raise if PCSO refused the request or answered with an error page."""
    title = await page.title()
    status = response.status if response is not None else None
    if (status is not None and status >= _HTTP_ERROR_FROM) or _ACCESS_DENIED in title.casefold():
        logger.warning("pcso_refused", status=status, title=title)
        raise LottoSourceUnavailableError


def _ensure_year_offered(day: date, years: set[str], field: str) -> None:
    if str(day.year) not in years:
        offered = sorted(int(y) for y in years if y.isdigit())
        span = f"{offered[0]} to {offered[-1]}" if offered else "no years"
        raise DomainValidationError(
            f"{field} must be in a year the PCSO search offers ({span}).", field=field
        )


async def _select_date(page: Page, day: date, month_id: str, day_id: str, year_id: str) -> None:
    await page.select_option(month_id, MONTH_NAMES[day.month - 1])
    await page.select_option(day_id, str(day.day))
    await page.select_option(year_id, str(day.year))
