"""A shared Chromium, started on first use and closed with the app."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from playwright.async_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    async_playwright,
)
from playwright.async_api import Error as PlaywrightError

ContextHook = Callable[[BrowserContext], Awaitable[None]]


class BrowserUnavailableError(RuntimeError):
    """Chromium could not be started: a server fault, not an upstream one.

    Deliberately not an ``AppError`` or a Playwright error, so it is neither
    mistaken for PCSO being unavailable (502) nor shown to clients; it surfaces
    as an opaque, logged 500.
    """


class PlaywrightBrowserManager:
    """Owns one Chromium for the whole app and hands out isolated pages.

    Chromium is launched lazily, so app startup and requests that never need a
    browser do not depend on it being installed. Each ``page()`` gets its own
    browser context (cookies, cache), and at most ``max_concurrency`` pages are
    open at once.
    """

    def __init__(
        self,
        *,
        headless: bool,
        max_concurrency: int,
        on_new_context: ContextHook | None = None,
    ) -> None:
        self._headless = headless
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._on_new_context = on_new_context
        self._lock = asyncio.Lock()
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None

    @asynccontextmanager
    async def page(self) -> AsyncIterator[Page]:
        """Open a page in a fresh context; the context is closed afterwards."""
        async with self._semaphore:
            browser = await self._ensure_browser()
            context = await browser.new_context()
            try:
                if self._on_new_context is not None:
                    await self._on_new_context(context)
                yield await context.new_page()
            finally:
                await context.close()

    async def aclose(self) -> None:
        """Close Chromium and stop Playwright, if they were started."""
        async with self._lock:
            if self._browser is not None:
                await self._browser.close()
                self._browser = None
            if self._playwright is not None:
                await self._playwright.stop()
                self._playwright = None

    async def _ensure_browser(self) -> Browser:
        async with self._lock:
            if self._browser is not None and self._browser.is_connected():
                return self._browser
            try:
                if self._playwright is None:
                    self._playwright = await async_playwright().start()
                self._browser = await self._playwright.chromium.launch(headless=self._headless)
            except PlaywrightError as exc:
                msg = f"Chromium could not be started: {exc.message.splitlines()[0]}"
                raise BrowserUnavailableError(msg) from exc
            return self._browser
