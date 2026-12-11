# Design

## Context

See `proposal.md` for the motivation and `specs/lotto-result-check/spec.md` for the behaviour. The facts that shape the approach:

- **The PCSO page blocks plain HTTP clients and headless browsers.** On 2026-12-11, from this machine, `GET https://www.pcso.gov.ph/searchlottoresult.aspx` returned `403 Access Denied` from `AkamaiGHost` for httpx (with and without browser-like headers), Playwright's headless Chromium, its full-browser headless mode (`channel="chromium"`), and installed Chrome headless. Only Chromium in a visible window (headed) received `200`.
- **The search is an ASP.NET WebForms postback.** Start and end month, day and year dropdowns and a game dropdown (with an "All Games" option) post back with `__VIEWSTATE`/`__EVENTVALIDATION`. The results appear as one HTML table with the columns *Lotto Game*, *Combinations* (for example `07-20-31-41-44-52`), *Draw Date* (`M/D/YYYY`), *Jackpot* and *Winners*. This comes from the page's public layout and has not been checked live yet. Task 1.1 confirms the control IDs and captures fixtures with a headed browser.
- **The codebase is a layered clean architecture.** Domain and application stay framework-free (import-linter), errors map to problem details by base class, and settings are built once in `create_app`. The `items` slice is the reference for file layout. This feature has no persistence, so it uses a results-source port instead of the `UnitOfWork`.

## Goals / Non-Goals

**Goals:**
- One search submission per check ("All Games", full date range), then filtering in code to the five 6-number games.
- Pure, fully unit-tested matching and parsing. The browser adapter only drives the page and returns HTML.
- Deterministic tests for the adapter, so CI never needs to reach pcso.gov.ph.

**Non-Goals:**
- Caching or storing draw results. Every request without `results_html` fetches live, as the spec requires.
- LLM or Ollama parsing. The parser sits behind its own function, so a fallback can be added later without changing the port.
- Getting around bot protection with stealth plugins, fingerprint spoofing, rotating proxies or CAPTCHA solving. The service runs an ordinary, unmodified browser. If PCSO blocks it, the live path returns 502 and clients fall back to `results_html`.
- Checking several combinations per request, or digit games.

## Decisions

### D1. Fetch with Playwright (headed Chromium), parse with BeautifulSoup
`infrastructure/lotto/pcso_source.py` opens a new browser context per check. It loads the search page, selects the start and end month, day and year and "All Games", clicks Search, waits for the results table or a "no results" marker, and returns `page.content()`. `infrastructure/lotto/pcso_parser.py` turns that HTML into `DrawResult`s. It uses `beautifulsoup4` with the stdlib `html.parser`, so no compiled dependency is needed.
- *Why:* plain HTTP and every headless mode are blocked, and a headed browser is not. Keeping parsing outside the browser lets it be unit-tested against saved HTML fixtures, and lets the same parser read `results_html` (D8).
- *Alternatives:* `httpx` with replayed viewstate and headless Chromium are both blocked (403). Extracting rows with `page.evaluate` JS would make parsing untestable without a browser. `selectolax`/`lxml` are faster, but speed does not matter for one table.

### D2. Browser lifecycle: lazy, shared, closed on shutdown
A `PlaywrightBrowserManager` (infrastructure) starts Playwright and launches Chromium on the first check, behind an `asyncio.Lock`. It is stored on `app.state` and closed in the lifespan `finally`. Concurrent checks share the browser but each gets its own context. An `asyncio.Semaphore` (setting `pcso_max_concurrency`, default 2) caps the number of simultaneous pages.
- *Why:* launching Chromium takes about 1 s and should not run on every request. Launching lazily keeps app startup, `/health/*`, and every non-lotto test free of a Chromium dependency.
- *Alternative:* launching in the lifespan makes startup fail wherever Chromium is missing, including unrelated e2e tests.

### D3. Ports and layers
- `domain/lotto/`: `LottoGame` enum (display name, max number, sort rank for 6/58 down to 6/42, and `from_pcso_name()` that matches on the `6/NN` token, so `Superlotto 6/49` and `SuperLotto 6/49` both resolve). `Combination` value object (6 distinct ints, 1–58, stored sorted). `DrawResult` (game, draw date, winning numbers). `DrawHit` and a pure `match(combination, draw) -> DrawHit | None`. `DateRange` value object, which validates order and the maximum span and raises `DomainValidationError` with `field`. `LottoResultSource` Protocol: `async def fetch(date_range) -> Sequence[DrawResult]`.
- `application/lotto/`: `CheckLottoCombination(source, parser, max_range_days).execute(command) -> LottoCheckView`. It validates inputs into value objects, gets draws from `parser.parse(command.results_html)` when the command carries a page and from `source.fetch(date_range)` otherwise, keeps draws inside the range, matches, sorts and counts. `LottoResultsParser` is a second domain Protocol: `parse(html: str) -> Sequence[DrawResult]`, raising `LottoResultsUnreadableError`.
- `infrastructure/lotto/`: parser (implements `LottoResultsParser`, and is also used by the Playwright source), Playwright source and browser manager.
- `presentation/api/v1/lotto/`: Pydantic schemas and the router. `deps.py` gets `get_lotto_result_source` (tests override it), `get_lotto_results_parser` and `get_check_lotto_combination`.
- import-linter: add `playwright` and `bs4` to the forbidden list for domain and application.

### D4. Validation split
Pydantic checks shape: ISO dates, a list of ints. Domain value objects check the rules: count, distinctness, range, date order and span. The errors become 422 through `DomainValidationError(field=...)`, so the rules are unit-tested without HTTP and match the existing `errors` array format. Out-of-range years are detected by the adapter when the year dropdown has no matching option, and also raise `DomainValidationError(field="start_date"|"end_date")`.

### D5. Upstream errors
`domain/errors.py` gets `UpstreamError(AppError)` (`code="upstream_error"`, mapped to **502**) and `UpstreamTimeoutError(UpstreamError)` (`code="upstream_timeout"`, mapped to **504**). Lotto-specific subclasses go in `domain/lotto/errors.py`: `LottoSourceUnavailableError` and `LottoResultsUnreadableError`. The adapter maps Playwright `TimeoutError` to the timeout error, and an "Access Denied" title, a non-2xx navigation response or a missing table to unavailable. The parser raises unreadable for any in-scope row whose numbers or date fail to parse. `detail` is a fixed sentence. The upstream status, title and URL are logged with structlog, never returned.
Failing to start Chromium (missing browser, broken image) is the service's own fault, not PCSO's. `PlaywrightBrowserManager` raises `BrowserUnavailableError` (a plain `RuntimeError`), which becomes the opaque, logged 500, so a broken image cannot pass for a PCSO outage.
- *Alternative:* returning 503 would read as "this service is down", but the fault is in a dependency, and 502/504 is the standard gateway meaning.

### D6. Settings
Added to `Settings`: `pcso_url` (default the search URL), `pcso_timeout_seconds` (default 45, for the whole navigate, submit and wait sequence), `pcso_max_concurrency` (2), `lotto_max_range_days` (366) and `browser_headless` (default `false`, because PCSO blocks headless browsers; tests set `true` because they never reach PCSO).

### D7. Testing the adapter without pcso.gov.ph
- **Parser** (`tests/unit/infrastructure/test_pcso_parser.py`): saved fixtures in `tests/fixtures/pcso/` (a search form, results with mixed games, no results, Access Denied, and a malformed row).
- **Source** (`tests/integration/test_pcso_source.py`): real headless Chromium, with `context.route("**/searchlottoresult.aspx", ...)` serving the form fixture on GET and the results fixture on POST. This exercises the form-filling flow, the timeout mapping (a route that never fulfils, with a short timeout) and the blocked mapping. These tests are marked `browser` and skipped when Chromium is not installed. CI installs it, so they run there.
- **Live** (`tests/live/test_pcso_live.py`): marked `live` and deselected by default (`-m "not live"` in addopts). It is run by hand to detect layout drift.
- **E2E**: the source is overridden with a fake via `app.dependency_overrides`. The `results_html` path uses the real parser with the saved fixtures.

### D8. Supplied results page (`results_html`)
The request schema has an optional `results_html: str` with `max_length=5_000_000`. Pydantic rejects longer values as 422 on `results_html`. When present, the use case parses it instead of fetching. A `LottoResultsUnreadableError` from parsing *supplied* HTML is converted to `DomainValidationError(field="results_html")` (422), because the client sent the bad page. The same error from a live fetch stays a 502. Draws outside the requested range are dropped in the use case, since a saved page can cover any dates.
- *Why:* it keeps the endpoint usable when PCSO blocks the service, using the same parser and matching, and with no new endpoint.
- *Alternative:* a separate upload endpoint (`multipart/form-data`) would duplicate the date and combination fields and their validation. One JSON field is simpler for a single client.

### D9. A visible browser without a screen (Docker, CI, servers)
Where there is no display, headed Chromium runs inside Xvfb. The runtime image installs `xvfb`. When `RCAD_BROWSER_HEADLESS` is not `true` and no `DISPLAY` is set, the entrypoint starts `Xvfb :99` in the background, exports `DISPLAY`, then `exec`s the app. The app stays PID 1 and receives SIGTERM directly, which `xvfb-run` would not pass on. On Windows or a desktop, a real Chromium window opens briefly for each check. Browser tests in CI run headless, because they only talk to `context.route` fixtures, never PCSO.
- *Alternative:* Chromium's `--headless=new` was tried and is blocked (see Context).

## Risks / Trade-offs

- [Akamai starts blocking headed Chromium too, or blocks it from a datacenter IP] → The live path returns 502 with a fixed message, and clients use `results_html`. The live test (`-m live`) shows when this happens. The design does not attempt evasion.
- [A Chromium window opens on the desktop for each local check] → Accepted. Set `RCAD_BROWSER_HEADLESS=true` to suppress it, at the cost of PCSO blocking the live path.
- [The PCSO layout or control IDs change] → The parser fails closed (502 plus a log line), not with silently wrong hits. The live test detects drift, and control IDs live in one constants block in the adapter.
- [Slow responses (browser plus ASP.NET postback, likely 3–10 s)] → Shared browser, per-request context, a timeout that maps to 504, and capped concurrency so a burst cannot open unlimited pages.
- [The Docker image is large: 2.13 GB measured on 2026-12-11, with Chromium, its headless shell, their system libraries and Xvfb] → Install them only in the runtime stage with `playwright install --with-deps chromium` and set `PLAYWRIGHT_BROWSERS_PATH` to a path the non-root user can read. This is accepted as the cost of the chosen approach.
- [Heavy use could look abusive to PCSO] → One submission per check, a concurrency cap, and no background polling.
- [Coverage gate at 90%] → Covered by the route-intercepted browser tests in CI. Locally, without Chromium, those tests skip, and coverage may dip. The README documents `uv run playwright install chromium`.

## Migration Plan

This is an additive endpoint with no schema migration. Deploy it as a normal release with Chromium in the image. To roll back, revert the release; no data is involved.
