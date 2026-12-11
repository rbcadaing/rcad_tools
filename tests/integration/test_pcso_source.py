"""PcsoResultSource driving real headless Chromium against saved PCSO pages.

Every request is intercepted with ``context.route``: the search page and its
postback are served from fixtures and anything else is aborted, so these tests
never reach pcso.gov.ph.
"""

import asyncio
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import date
from urllib.parse import parse_qs

import pytest
from playwright.async_api import BrowserContext, Route
from structlog.testing import capture_logs

from rcad_tools.domain.errors import DomainValidationError
from rcad_tools.domain.lotto.errors import (
    LottoResultsUnreadableError,
    LottoSourceTimeoutError,
    LottoSourceUnavailableError,
)
from rcad_tools.domain.lotto.games import LottoGame
from rcad_tools.domain.lotto.value_objects import DateRange
from rcad_tools.infrastructure.lotto.browser import (
    BrowserUnavailableError,
    PlaywrightBrowserManager,
)
from rcad_tools.infrastructure.lotto.pcso_parser import PcsoResultsParser
from rcad_tools.infrastructure.lotto.pcso_source import PcsoResultSource
from tests.fixtures.pcso import load

pytestmark = pytest.mark.browser

URL = "http://pcso.test/searchlottoresult.aspx"
NOVEMBER = DateRange(date(2026, 11, 1), date(2026, 11, 30))

Handler = Callable[[Route], Awaitable[None]]


class FakePcso:
    """Serves fixtures for the search page; records every form submission."""

    def __init__(self) -> None:
        self.get: Handler = self.html("search_form.html")
        self.post: Handler = self.html("results_mixed_games.html")
        self.submissions: list[dict[str, list[str]]] = []

    @staticmethod
    def html(name: str, status: int = 200) -> Handler:
        async def handler(route: Route) -> None:
            await route.fulfill(status=status, content_type="text/html", body=load(name))

        return handler

    async def install(self, context: BrowserContext) -> None:
        await context.route("**/*", lambda route: route.abort())
        await context.route(URL, self._dispatch)

    async def _dispatch(self, route: Route) -> None:
        if route.request.method == "POST":
            self.submissions.append(parse_qs(route.request.post_data or ""))
            await self.post(route)
        else:
            await self.get(route)


@pytest.fixture
def pcso() -> FakePcso:
    return FakePcso()


@pytest.fixture
async def browser(pcso: FakePcso) -> AsyncIterator[PlaywrightBrowserManager]:
    manager = PlaywrightBrowserManager(
        headless=True, max_concurrency=2, on_new_context=pcso.install
    )
    try:
        async with manager.page():
            pass
    except BrowserUnavailableError as exc:
        await manager.aclose()
        reason = str(exc)
        if os.environ.get("CI"):
            pytest.fail(f"{reason}. CI must run the browser tests.")
        pytest.skip(reason)
    yield manager
    await manager.aclose()


def source(browser: PlaywrightBrowserManager, timeout_seconds: float = 20) -> PcsoResultSource:
    return PcsoResultSource(browser, PcsoResultsParser(), url=URL, timeout_seconds=timeout_seconds)


def field(submission: dict[str, list[str]], control: str) -> str:
    [value] = submission[f"ctl00$ctl00$cphContainer$cpContent${control}"]
    return value


async def test_submits_all_games_search_and_parses_results(
    browser: PlaywrightBrowserManager, pcso: FakePcso
) -> None:
    with capture_logs() as logs:
        draws = await source(browser).fetch(NOVEMBER)

    assert len(draws) == 66
    assert {d.game for d in draws} == set(LottoGame)
    [submitted] = pcso.submissions
    assert field(submitted, "ddlStartMonth") == "November"
    assert field(submitted, "ddlStartDate") == "1"
    assert field(submitted, "ddlStartYear") == "2026"
    assert field(submitted, "ddlEndMonth") == "November"
    assert field(submitted, "ddlEndDay") == "30"
    assert field(submitted, "ddlEndYear") == "2026"
    assert field(submitted, "ddlSelectGame") == "0"
    [fetched] = [e for e in logs if e["event"] == "pcso_fetch"]
    assert fetched["draws"] == 66


async def test_no_results_returns_empty(browser: PlaywrightBrowserManager, pcso: FakePcso) -> None:
    pcso.post = pcso.html("results_empty.html")

    assert await source(browser).fetch(NOVEMBER) == []


@pytest.mark.parametrize("stage", ["get", "post"])
async def test_access_denied_is_unavailable(
    browser: PlaywrightBrowserManager, pcso: FakePcso, stage: str
) -> None:
    setattr(pcso, stage, pcso.html("access_denied.html", status=403))

    with pytest.raises(LottoSourceUnavailableError):
        await source(browser).fetch(NOVEMBER)


async def test_server_error_is_unavailable(
    browser: PlaywrightBrowserManager, pcso: FakePcso
) -> None:
    pcso.post = pcso.html("results_mixed_games.html", status=500)

    with pytest.raises(LottoSourceUnavailableError):
        await source(browser).fetch(NOVEMBER)


async def test_network_failure_is_unavailable(
    browser: PlaywrightBrowserManager, pcso: FakePcso
) -> None:
    async def refuse(route: Route) -> None:
        await route.abort("connectionrefused")

    pcso.get = refuse

    with pytest.raises(LottoSourceUnavailableError):
        await source(browser).fetch(NOVEMBER)


async def test_page_without_form_is_unreadable(
    browser: PlaywrightBrowserManager, pcso: FakePcso
) -> None:
    pcso.get = _body("<html><title>Maintenance</title><body>Back soon</body></html>")

    with pytest.raises(LottoResultsUnreadableError):
        await source(browser).fetch(NOVEMBER)


async def test_malformed_results_are_unreadable(
    browser: PlaywrightBrowserManager, pcso: FakePcso
) -> None:
    pcso.post = pcso.html("results_malformed_row.html")

    with capture_logs() as logs, pytest.raises(LottoResultsUnreadableError):
        await source(browser).fetch(NOVEMBER)

    assert [e["event"] for e in logs if e["log_level"] == "warning"] == ["pcso_results_unreadable"]


async def test_slow_postback_times_out(browser: PlaywrightBrowserManager, pcso: FakePcso) -> None:
    async def hang(route: Route) -> None:
        await asyncio.sleep(5)
        await route.abort()

    pcso.post = hang

    with pytest.raises(LottoSourceTimeoutError):
        await source(browser, timeout_seconds=1).fetch(NOVEMBER)


@pytest.mark.parametrize(
    ("date_range", "field_name"),
    [
        (DateRange(date(2015, 12, 1), date(2016, 1, 31)), "start_date"),
        (DateRange(date(2026, 12, 1), date(2027, 1, 31)), "end_date"),
    ],
)
async def test_years_not_offered_are_rejected(
    browser: PlaywrightBrowserManager, pcso: FakePcso, date_range: DateRange, field_name: str
) -> None:
    with pytest.raises(DomainValidationError, match="2016 to 2026") as exc_info:
        await source(browser).fetch(date_range)

    assert exc_info.value.field == field_name
    assert pcso.submissions == []


def _body(html: str) -> Handler:
    async def handler(route: Route) -> None:
        await route.fulfill(status=200, content_type="text/html", body=html)

    return handler


async def test_manager_close_without_launch_is_a_no_op() -> None:
    manager = PlaywrightBrowserManager(headless=True, max_concurrency=1)

    await manager.aclose()
    await manager.aclose()


async def test_manager_relaunches_after_browser_disconnects(
    browser: PlaywrightBrowserManager,
) -> None:
    async with browser.page() as page:
        first = page.context.browser
        assert first is not None
        await first.close()

    async with browser.page() as page:
        second = page.context.browser

    assert second is not None
    assert second is not first
    assert second.is_connected()


@pytest.mark.usefixtures("browser")  # skips when Chromium is not installed
async def test_manager_caps_concurrent_pages(pcso: FakePcso) -> None:
    manager = PlaywrightBrowserManager(
        headless=True, max_concurrency=1, on_new_context=pcso.install
    )
    open_pages = 0
    peak = 0

    async def use_page() -> None:
        nonlocal open_pages, peak
        async with manager.page():
            open_pages += 1
            peak = max(peak, open_pages)
            await asyncio.sleep(0.2)
            open_pages -= 1

    try:
        await asyncio.gather(use_page(), use_page(), use_page())
    finally:
        await manager.aclose()

    assert peak == 1
