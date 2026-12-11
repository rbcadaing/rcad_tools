# Proposal

## Why

Checking a personal lotto combination against past PCSO draws means opening the PCSO search page, choosing a date range, and comparing every row by eye across five games. An API endpoint that does the lookup and comparison removes that manual work and returns only the draws where the combination matched.

## What Changes

- New endpoint `POST /api/v1/lotto/check`. It accepts a start date, an end date, and one 6-number combination, and returns every draw in that range where the combination matched at least one winning number. Each hit gives the game, the draw date, the winning numbers, the matched numbers and the match count.
- Only the five Philippine 6-number lotto games are checked: Ultra Lotto 6/58, Grand Lotto 6/55, Superlotto 6/49, Megalotto 6/45 and Lotto 6/42. Digit games (6D, 4D, 3D, 2D) are ignored.
- By default, results are read live from `https://www.pcso.gov.ph/searchlottoresult.aspx` on every request. The page is protected by Akamai bot detection. On 2026-12-11, a plain HTTP client and every headless browser mode got `403 Access Denied`, and only a visible (headed) Chromium window got through. The service therefore drives a headed Chromium (Playwright) to fill in and submit the search form, using a virtual display (Xvfb) where there is no screen, such as in Docker. It then parses the results table in code.
- Fallback when PCSO blocks the service: the request may include `results_html`, the PCSO results page saved from the client's own browser. The service then checks against that page and does not contact PCSO.
- New upstream error responses: 502 when PCSO blocks the request, returns an error, or sends a page that cannot be parsed, and 504 when it does not answer in time. Both use the existing problem-details format. A supplied `results_html` page that cannot be read is the client's input, so it returns 422.
- New settings for the PCSO URL, the fetch timeout and the maximum date-range length.
- No LLM is used. Parsing is deterministic. Ollama stays out of scope until the page layout proves unstable.
- No database changes. Results are not stored or cached.

## Capabilities

### New Capabilities
- `lotto-result-check`: checking a lotto combination against PCSO 6-number game draws over a date range. Covers request validation, which games are in scope, how matches are computed, the response shape, and the behaviour when the results source fails.

### Modified Capabilities
<!-- None. `openspec/specs/` holds no capabilities yet; the error-format capability from setup-fastapi-clean-architecture is still in flight and its problem-details contract is reused unchanged. -->

## Impact

- **Code**: new `lotto` slice in every layer (`domain/lotto`, `application/lotto`, `infrastructure/lotto`, `presentation/api/v1/lotto`). It also adds a new upstream error base class in `domain/errors.py` and its status mapping in `presentation/errors.py`, new settings, and the browser lifecycle in `main.py`.
- **API**: one new route. Existing routes are unchanged.
- **Dependencies**: `playwright` (runtime; Chromium must be installed with `playwright install chromium`) and `beautifulsoup4` (HTML parsing).
- **Docker / CI**: the runtime image needs Chromium, its system libraries and Xvfb, which add several hundred MB. CI must install Chromium so that the adapter tests can run.
- **External system**: every live check sends one form submission to pcso.gov.ph. Availability depends on PCSO and on its bot protection continuing to let a headed browser through; `results_html` keeps the endpoint usable when it does not.
