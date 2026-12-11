"""PlaywrightBrowserManager launch failures, without a real browser."""

from typing import Any

import pytest
from playwright.async_api import Error as PlaywrightError

from rcad_tools.domain.errors import AppError
from rcad_tools.infrastructure.lotto import browser as browser_module
from rcad_tools.infrastructure.lotto.browser import (
    BrowserUnavailableError,
    PlaywrightBrowserManager,
)


class _FailingChromium:
    async def launch(self, **_: Any) -> None:
        msg = "Executable doesn't exist at /nowhere/chrome\nmore detail"
        raise PlaywrightError(msg)


class _FakePlaywright:
    chromium = _FailingChromium()
    stopped = False

    async def stop(self) -> None:
        self.stopped = True


class _Starter:
    def __init__(self, playwright: _FakePlaywright) -> None:
        self._playwright = playwright

    async def start(self) -> _FakePlaywright:
        return self._playwright


async def test_launch_failure_is_a_server_error_not_an_upstream_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = _FakePlaywright()
    monkeypatch.setattr(browser_module, "async_playwright", lambda: _Starter(fake))
    manager = PlaywrightBrowserManager(headless=True, max_concurrency=1)

    with pytest.raises(BrowserUnavailableError, match="Executable doesn't exist") as exc_info:
        async with manager.page():
            pass

    assert not isinstance(exc_info.value, (AppError, PlaywrightError))
    await manager.aclose()
    assert fake.stopped
