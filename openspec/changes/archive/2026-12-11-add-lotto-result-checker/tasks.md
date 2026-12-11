# Tasks

## 1. Spike and dependencies

- [x] 1.1 Spike against the live PCSO site from a scratch script (not in `src/`). Headless modes are blocked (403), so use headed Playwright Chromium to load `searchlottoresult.aspx`, record the dropdown and button control IDs, the available year range and the results-table markup, and run one "All Games" search for a known month. Verify the results table renders without an Access Denied page.
- [x] 1.2 Save sanitised fixtures from the spike to `tests/fixtures/pcso/`: `search_form.html`, `results_mixed_games.html` (6/58, 6/55, 6/49, 6/45, 6/42 plus digit games), `results_empty.html` and `access_denied.html`. Hand-edit `results_malformed_row.html` from the mixed fixture. Verify that each file opens in a browser and shows the expected content.
- [x] 1.3 Add `playwright` and `beautifulsoup4` to `[project].dependencies`. Register the pytest markers `browser` and `live`, and add `-m "not live"` to `addopts`. Add `playwright` and `bs4` to the forbidden-modules contract for domain and application. Verify that `uv sync --all-extras`, `uv run playwright install chromium` and `uv run lint-imports` succeed.

## 2. Domain

- [x] 2.1 Add `UpstreamError` and `UpstreamTimeoutError` to `domain/errors.py`, and map them to 502 and 504 in `presentation/errors.py`. Verify a unit test in `tests/unit/presentation` (or an e2e test with a throwaway route) renders both as problem details with `request_id`.
- [x] 2.2 Implement `domain/lotto/`: the `LottoGame` enum with `from_pcso_name()`, the `Combination` and `DateRange` value objects, the `DrawResult` and `DrawHit` entities, pure `match()`, the `LottoResultSource` Protocol and `errors.py` (`LottoSourceUnavailableError`, `LottoResultsUnreadableError`). Verify that unit tests in `tests/unit/domain/test_lotto.py` cover count, duplicate and range errors (with `field`), reversed, over-long and single-day ranges, game-name variants and unknown games, partial, no and above-range matches, and order independence.

## 3. Application

- [x] 3.1 Implement `application/lotto/dto.py` (`CheckLottoCommand`, `LottoCheckView`, `DrawHitView`) and the `CheckLottoCombination` use case: validate, fetch, filter to the five games, match, sort (newest date first, then 6/58→6/42), and count `draws_checked`. Add `FakeLottoResultSource` to `tests/fakes.py`. Verify that `tests/unit/application/test_lotto_use_cases.py` covers hits, no hits, digit games excluded from `draws_checked`, ordering, validation before fetch (the fake records no call), and propagation of source errors.

- [x] 3.2 Add the `LottoResultsParser` Protocol to `domain/lotto/`, give `CheckLottoCombination` a parser and `CheckLottoCommand` an optional `results_html`. Parse the supplied page instead of fetching, and turn `LottoResultsUnreadableError` from a supplied page into `DomainValidationError(field="results_html")`. Add `FakeLottoResultsParser` to `tests/fakes.py`. Verify that the use-case tests cover: a supplied page used with no fetch, out-of-range draws in a supplied page dropped, an unreadable supplied page giving 422 on `results_html`, and an unreadable live page still raising the upstream error.

## 4. Infrastructure

- [x] 4.1 Add the `pcso_url`, `pcso_timeout_seconds`, `pcso_max_concurrency`, `lotto_max_range_days` and `browser_headless` settings, and document them in `.env.example`. Verify that a settings unit test covers the defaults and env overrides.
- [x] 4.2 Implement `infrastructure/lotto/pcso_parser.py` (`PcsoResultsParser`, implementing `LottoResultsParser`: HTML → `list[DrawResult]`, skipping out-of-scope games and raising `LottoResultsUnreadableError` on a missing table or a bad in-scope row). Verify that `tests/unit/infrastructure/test_pcso_parser.py` passes against every fixture from 1.2, including that digit-game rows are not returned.
- [x] 4.3 Implement `infrastructure/lotto/browser.py` (`PlaywrightBrowserManager`: lazy launch behind a lock, headed or headless per `browser_headless`, concurrency semaphore, `aclose()`) and `infrastructure/lotto/pcso_source.py` (`PcsoResultSource`: fill and submit the form, reject years not offered with `DomainValidationError`, map timeouts, Access Denied and non-2xx responses to the upstream errors, and log the fetch duration and row count). Verify that `tests/integration/test_pcso_source.py` (marked `browser`, using `context.route` with the fixtures) covers success, an empty result, blocked, timeout and an unsupported year, and skips cleanly when Chromium is absent.
- [x] 4.4 Add `tests/live/test_pcso_live.py` (marked `live`), which runs one real check for a recent month. Verify that the default `uv run pytest` deselects it and that `uv run pytest -m live` passes once by hand.

## 5. Presentation and wiring

- [x] 5.1 Create the browser manager in `create_app`'s lifespan (stored on `app.state`, closed in `finally`), and add `get_lotto_result_source`, `get_lotto_results_parser` and `get_check_lotto_combination` to `presentation/deps.py`. Verify that the existing e2e and health tests still pass without Chromium installed.
- [x] 5.2 Add `presentation/api/v1/lotto/{schemas,router}.py` with `POST /api/v1/lotto/check`, and include the router in the v1 aggregate. Verify that `tests/e2e/test_lotto_api.py` (with the source overridden by the fake) covers every scenario in `specs/lotto-result-check/spec.md`: 200 with hits, no hits, the 422 cases with `errors` fields, 502 blocked or unreadable, 504 timeout, one fetch per request, and the `results_html` cases (used instead of PCSO, out-of-range draws dropped, too large and unreadable giving 422).
- [x] 5.3 Document the endpoint in the README: an example request and response, the `results_html` fallback (how to save the page from a browser), why the browser runs headed, the Chromium install step, the new settings in the configuration table, and the live-test command. Add the lotto slice and the upstream errors to CLAUDE.md's architecture notes. Verify that the documented `curl` example returns 200 against a locally running app.

## 6. Container and CI

- [x] 6.1 Update the Dockerfile so the runtime stage installs Chromium, its system dependencies and `xvfb` (`playwright install --with-deps chromium`, with `PLAYWRIGHT_BROWSERS_PATH` readable by the non-root `app` user), and make `docker/entrypoint.sh` start `Xvfb` and export `DISPLAY` unless `RCAD_BROWSER_HEADLESS=true`. Verify that `docker build .` succeeds, the container is healthy, and a check request returns 200 or a 502/504 problem (not 500).
- [x] 6.2 Add a cached `uv run playwright install --with-deps chromium` step to `.github/workflows/ci.yml` before pytest. Verify that the `browser`-marked tests run (not skip) in the CI log and that coverage stays ≥ 90%.

## 7. Integration check

- [x] 7.1 Run the full gate: `uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports && uv run pytest --cov`, plus `uv run alembic check` to confirm there is no schema drift. Verify that everything passes.

## Workflow follow-up

- Archive the change after review so that `lotto-result-check` lands in `openspec/specs/`.
