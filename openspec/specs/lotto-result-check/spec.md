# lotto-result-check Specification

## Purpose

Lets a client check one lotto combination against official PCSO results for the five Philippine 6-number games over a date range, and see which draws it matched and by which numbers.

## Requirements

### Requirement: Check endpoint accepts a date range and one combination
The system SHALL expose `POST /api/v1/lotto/check` that accepts a JSON body with `start_date` and `end_date` (ISO `YYYY-MM-DD`, inclusive) and `combination` (exactly 6 distinct integers from 1 to 58, in any order). A successful check SHALL return 200.

#### Scenario: Valid request
- **WHEN** a client posts `{"start_date": "2026-11-01", "end_date": "2026-11-30", "combination": [5, 12, 23, 34, 45, 56]}`
- **THEN** the response status is 200 with a JSON body that echoes the request

#### Scenario: Wrong number count
- **WHEN** a client posts a `combination` with 5 or 7 numbers
- **THEN** the response status is 422 with an `errors` entry for `combination`

#### Scenario: Duplicate numbers
- **WHEN** a client posts `combination` `[1, 1, 2, 3, 4, 5]`
- **THEN** the response status is 422 with an `errors` entry for `combination`

#### Scenario: Number out of range
- **WHEN** a client posts a `combination` containing `0` or `59`
- **THEN** the response status is 422 with an `errors` entry for `combination`

### Requirement: Date range is validated
The system SHALL reject a request whose `start_date` is after its `end_date`, whose range spans more days than the configured maximum (default 366, counting both ends), or that falls outside the years the PCSO search offers. Rejections SHALL return 422 before any request is sent to PCSO.

#### Scenario: Reversed range
- **WHEN** a client posts `start_date` `2026-12-01` and `end_date` `2026-11-01`
- **THEN** the response status is 422 with an `errors` entry for `start_date`, and PCSO is not contacted

#### Scenario: Range too long
- **WHEN** a client posts a range of 400 days with the default maximum
- **THEN** the response status is 422 and `detail` states the maximum number of days

#### Scenario: Single-day range
- **WHEN** a client posts the same date as `start_date` and `end_date`
- **THEN** the check covers the draws held on that date

### Requirement: Only the five 6-number games are checked
The system SHALL compare the combination only against draws of Ultra Lotto 6/58, Grand Lotto 6/55, Superlotto 6/49, Megalotto 6/45 and Lotto 6/42, and SHALL ignore every other PCSO game in the results.

#### Scenario: Digit games ignored
- **GIVEN** the PCSO results for the range include 6D, 4D, 3D and 2D draws
- **WHEN** the combination shares digits with those draws
- **THEN** none of those draws appear in `hits` or count toward `draws_checked`

### Requirement: A hit is any draw sharing at least one number
For each in-scope draw in the range, the system SHALL compute the numbers that appear both in the combination and in the draw's winning numbers. The system SHALL report the draw as a hit when at least one number matches. Draw order and combination order SHALL NOT affect matching.

#### Scenario: Partial match
- **GIVEN** a Megalotto 6/45 draw on 2026-11-20 with winning numbers 03-11-19-27-38-44
- **WHEN** the combination is `[44, 3, 8, 15, 22, 40]`
- **THEN** `hits` contains that draw with `matched_numbers` `[3, 44]` and `match_count` 2

#### Scenario: No shared numbers
- **WHEN** a draw shares no number with the combination
- **THEN** the draw does not appear in `hits` but counts toward `draws_checked`

#### Scenario: Numbers above a game's range
- **GIVEN** a combination containing 50 and a Lotto 6/42 draw
- **WHEN** the check runs
- **THEN** 50 never appears in that draw's `matched_numbers`, and the combination is still checked against the draw's other numbers

### Requirement: Response lists hits with game, numbers and draw date
The response SHALL contain `start_date`, `end_date`, `combination` (sorted ascending), `draws_checked` (in-scope draws found in the range), and `hits`. Each hit SHALL give `game` (for example `"Ultra Lotto 6/58"`), `draw_date` (ISO date), `winning_numbers` (as PCSO lists them), `matched_numbers` (ascending) and `match_count`. Hits SHALL be ordered by `draw_date` newest first, then by game from 6/58 down to 6/42.

#### Scenario: Hit fields
- **WHEN** a check finds a match in a Grand Lotto 6/55 draw on 2026-11-18
- **THEN** that hit has `game` `"Grand Lotto 6/55"`, `draw_date` `"2026-11-18"`, the six `winning_numbers`, and `matched_numbers` and `match_count` consistent with each other

#### Scenario: Ordering
- **GIVEN** hits on 2026-11-18 for 6/55 and 6/45, and a hit on 2026-11-20 for 6/42
- **WHEN** the response is returned
- **THEN** `hits` lists the 6/42 hit on 2026-11-20 first, then the 6/55 hit, then the 6/45 hit

#### Scenario: No hits
- **WHEN** no in-scope draw in the range shares a number with the combination
- **THEN** the response status is 200 with `hits` an empty list and `draws_checked` the number of draws compared

### Requirement: Results come live from the PCSO search page
When the request does not include `results_html`, the system SHALL fetch the draws from the PCSO lotto results search (`https://www.pcso.gov.ph/searchlottoresult.aspx` by default, configurable) for the requested date range. It SHALL NOT serve results it stored earlier.

#### Scenario: Fresh fetch per request
- **WHEN** two identical check requests without `results_html` are made one after another
- **THEN** the PCSO search is queried once for each request

### Requirement: Client may supply the PCSO results page
The request MAY include `results_html`: the HTML of a PCSO lotto results page saved by the client, at most 5,000,000 characters. When it is present, the system SHALL check the combination against the draws in that page, SHALL NOT contact PCSO, and SHALL ignore draws in the page that fall outside the requested date range.

#### Scenario: Supplied page used instead of PCSO
- **WHEN** a client posts a valid check with `results_html` holding a saved PCSO results page
- **THEN** the response status is 200 with hits computed from that page, and PCSO is not contacted

#### Scenario: Supplied page covers more dates than requested
- **GIVEN** a supplied page with draws from October and November 2026
- **WHEN** the request's range is 2026-11-01 to 2026-11-30
- **THEN** only the November draws count toward `draws_checked` and `hits`

#### Scenario: Supplied page too large
- **WHEN** a client posts `results_html` longer than 5,000,000 characters
- **THEN** the response status is 422 with an `errors` entry for `results_html`

### Requirement: An unreadable supplied page is a client error
When the supplied `results_html` has no recognisable PCSO results table, or an in-scope row whose combination or draw date cannot be parsed, the system SHALL respond 422 with an `errors` entry for `results_html`, not a gateway error.

#### Scenario: Wrong page supplied
- **WHEN** a client posts `results_html` holding an unrelated page or PCSO's "Access Denied" page
- **THEN** the response status is 422 with an `errors` entry for `results_html`

### Requirement: Results-source failures are reported as gateway errors
During a live fetch, when PCSO refuses the request, returns an error page, or returns a page whose results table cannot be recognised, the system SHALL respond 502. When PCSO does not respond within the configured timeout, the system SHALL respond 504. Both responses SHALL be problem details whose `detail` contains no upstream page content.

#### Scenario: Blocked by PCSO
- **GIVEN** PCSO answers with an "Access Denied" page
- **WHEN** a client submits a valid check
- **THEN** the response status is 502 with content type `application/problem+json` and a `request_id`

#### Scenario: Unrecognised page layout
- **GIVEN** PCSO returns a page without the expected results table
- **WHEN** a client submits a valid check
- **THEN** the response status is 502 and the failure is logged with the request ID

#### Scenario: Timeout
- **GIVEN** PCSO does not finish responding within the configured timeout
- **WHEN** a client submits a valid check
- **THEN** the response status is 504

#### Scenario: Unparseable row
- **GIVEN** an in-scope result row whose combination or draw date cannot be parsed
- **WHEN** the check runs
- **THEN** the response status is 502 rather than a result that silently skips the draw
