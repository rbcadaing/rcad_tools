"""Scenarios from specs/lotto-result-check, over HTTP with the live source faked."""

from datetime import date
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from structlog.testing import capture_logs

from rcad_tools.domain.lotto.draws import DrawResult
from rcad_tools.domain.lotto.errors import (
    LottoResultsUnreadableError,
    LottoSourceTimeoutError,
    LottoSourceUnavailableError,
)
from rcad_tools.domain.lotto.games import LottoGame
from rcad_tools.domain.lotto.value_objects import DateRange
from rcad_tools.infrastructure.lotto.browser import BrowserUnavailableError
from rcad_tools.presentation.deps import get_lotto_result_source
from tests.fakes import FakeLottoResultSource
from tests.fixtures.pcso import load

URL = "/api/v1/lotto/check"
PROBLEM = "application/problem+json"


def draw(game: LottoGame, day: date, *numbers: int) -> DrawResult:
    return DrawResult(game=game, draw_date=day, numbers=numbers)


def body(**overrides: Any) -> dict[str, Any]:
    return {
        "start_date": "2026-11-01",
        "end_date": "2026-11-30",
        "combination": [5, 12, 23, 34, 45, 56],
    } | overrides


@pytest.fixture
def source() -> FakeLottoResultSource:
    return FakeLottoResultSource()


@pytest.fixture
def app(app: FastAPI, source: FakeLottoResultSource) -> FastAPI:
    app.dependency_overrides[get_lotto_result_source] = lambda: source
    return app


def error_fields(response: httpx.Response) -> set[str]:
    return {e["field"].split(".")[0] for e in response.json()["errors"]}


class TestValidRequest:
    async def test_echoes_request_and_reports_hits(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource
    ) -> None:
        source.draws = [draw(LottoGame.MEGALOTTO, date(2026, 11, 20), 3, 11, 19, 27, 38, 44)]

        response = await client.post(URL, json=body(combination=[44, 3, 8, 15, 22, 40]))

        assert response.status_code == 200
        assert response.json() == {
            "start_date": "2026-11-01",
            "end_date": "2026-11-30",
            "combination": [3, 8, 15, 22, 40, 44],
            "draws_checked": 1,
            "hits": [
                {
                    "game": "Megalotto 6/45",
                    "draw_date": "2026-11-20",
                    "winning_numbers": [3, 11, 19, 27, 38, 44],
                    "matched_numbers": [3, 44],
                    "match_count": 2,
                }
            ],
        }
        assert source.calls == [DateRange(date(2026, 11, 1), date(2026, 11, 30))]

    async def test_no_hits(self, client: httpx.AsyncClient, source: FakeLottoResultSource) -> None:
        source.draws = [draw(LottoGame.LOTTO, date(2026, 11, 3), 1, 2, 3, 4, 6, 7)]

        response = await client.post(URL, json=body())

        assert response.status_code == 200
        assert response.json()["hits"] == []
        assert response.json()["draws_checked"] == 1

    async def test_ordering_newest_first_then_game(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource
    ) -> None:
        source.draws = [
            draw(LottoGame.MEGALOTTO, date(2026, 11, 18), 5, 1, 2, 3, 4, 6),
            draw(LottoGame.LOTTO, date(2026, 11, 20), 5, 1, 2, 3, 4, 6),
            draw(LottoGame.GRAND_LOTTO, date(2026, 11, 18), 5, 1, 2, 3, 4, 6),
        ]

        response = await client.post(URL, json=body())

        assert [(h["draw_date"], h["game"]) for h in response.json()["hits"]] == [
            ("2026-11-20", "Lotto 6/42"),
            ("2026-11-18", "Grand Lotto 6/55"),
            ("2026-11-18", "Megalotto 6/45"),
        ]

    async def test_single_day_range(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource
    ) -> None:
        response = await client.post(URL, json=body(start_date="2026-11-05", end_date="2026-11-05"))

        assert response.status_code == 200
        assert source.calls == [DateRange(date(2026, 11, 5), date(2026, 11, 5))]

    async def test_fresh_fetch_per_request(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource
    ) -> None:
        await client.post(URL, json=body())
        await client.post(URL, json=body())

        assert len(source.calls) == 2


class TestInvalidRequest:
    @pytest.mark.parametrize(
        "combination",
        [
            [1, 2, 3, 4, 5],
            [1, 2, 3, 4, 5, 6, 7],
            [1, 1, 2, 3, 4, 5],
            [0, 1, 2, 3, 4, 5],
            [1, 2, 3, 4, 5, 59],
            [1, 2, 3, 4, 5, "6"],
            [1, 2, 3, 4, 5, True],
            [1, 2, 3, 4, 5, 6.5],
        ],
    )
    async def test_bad_combination(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource, combination: list[Any]
    ) -> None:
        response = await client.post(URL, json=body(combination=combination))

        assert response.status_code == 422
        assert response.headers["content-type"] == PROBLEM
        assert error_fields(response) == {"combination"}
        assert source.calls == []

    async def test_reversed_range(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource
    ) -> None:
        response = await client.post(URL, json=body(start_date="2026-12-01", end_date="2026-11-01"))

        assert response.status_code == 422
        assert error_fields(response) == {"start_date"}
        assert source.calls == []

    async def test_range_too_long(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource
    ) -> None:
        response = await client.post(URL, json=body(start_date="2025-10-27", end_date="2026-11-30"))

        assert response.status_code == 422
        assert "366 days" in response.json()["detail"]
        assert source.calls == []

    @pytest.mark.parametrize(
        "payload",
        [
            {"end_date": "2026-11-30", "combination": [1, 2, 3, 4, 5, 6]},
            body(start_date="2026-13-01"),
            body(combination=None),
        ],
    )
    async def test_malformed_body(self, client: httpx.AsyncClient, payload: dict[str, Any]) -> None:
        response = await client.post(URL, json=payload)

        assert response.status_code == 422
        assert response.headers["content-type"] == PROBLEM


class TestUpstreamFailures:
    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (LottoSourceUnavailableError(), 502, "lotto_source_unavailable"),
            (LottoResultsUnreadableError(), 502, "lotto_results_unreadable"),
            (LottoSourceTimeoutError(), 504, "lotto_source_timeout"),
        ],
    )
    async def test_gateway_errors(
        self,
        client: httpx.AsyncClient,
        source: FakeLottoResultSource,
        error: Exception,
        status: int,
        code: str,
    ) -> None:
        source.error = error

        response = await client.post(URL, json=body())

        assert response.status_code == status
        assert response.headers["content-type"] == PROBLEM
        problem = response.json()
        assert problem["type"] == f"/problems/{code}"
        assert problem["request_id"] == response.headers["x-request-id"]
        assert "<" not in problem["detail"]

    async def test_unreadable_page_is_logged_with_request_id(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource
    ) -> None:
        source.error = LottoResultsUnreadableError()

        with capture_logs() as logs:
            response = await client.post(URL, json=body())

        [access] = [e for e in logs if e.get("event") == "request"]
        assert access["status"] == 502
        assert access["request_id"] == response.headers["x-request-id"]

    async def test_browser_failure_is_an_opaque_500_not_a_gateway_error(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource
    ) -> None:
        source.error = BrowserUnavailableError("Chromium could not be started: /opt/secret/path")

        with capture_logs() as logs:
            response = await client.post(URL, json=body())

        assert response.status_code == 500
        assert response.headers["content-type"] == PROBLEM
        assert "/opt/secret/path" not in response.text
        assert [e["event"] for e in logs if e.get("log_level") == "error"] == [
            "unhandled_exception"
        ]


class TestSuppliedResultsPage:
    async def test_supplied_page_used_instead_of_pcso(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource
    ) -> None:
        response = await client.post(
            URL,
            json=body(
                combination=[12, 56, 3, 1, 2, 4], results_html=load("results_mixed_games.html")
            ),
        )

        assert response.status_code == 200
        assert source.calls == []
        result = response.json()
        assert result["draws_checked"] == 66
        ultra = [h for h in result["hits"] if h["game"] == "Ultra Lotto 6/58"]
        assert {
            "game": "Ultra Lotto 6/58",
            "draw_date": "2026-11-29",
            "winning_numbers": [12, 56, 3, 29, 36, 39],
            "matched_numbers": [3, 12, 56],
            "match_count": 3,
        } in ultra
        assert all(not h["game"].startswith(("2D", "3D", "4D", "6D")) for h in result["hits"])

    async def test_supplied_page_draws_outside_range_dropped(
        self, client: httpx.AsyncClient
    ) -> None:
        response = await client.post(
            URL,
            json=body(
                start_date="2026-11-29",
                end_date="2026-11-30",
                results_html=load("results_mixed_games.html"),
            ),
        )

        assert response.status_code == 200
        dates = {h["draw_date"] for h in response.json()["hits"]}
        assert dates <= {"2026-11-29", "2026-11-30"}
        assert 0 < response.json()["draws_checked"] < 66

    async def test_supplied_page_too_large(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource
    ) -> None:
        response = await client.post(URL, json=body(results_html="x" * 5_000_001))

        assert response.status_code == 422
        assert error_fields(response) == {"results_html"}
        assert source.calls == []

    @pytest.mark.parametrize(
        "html",
        [
            load("access_denied.html"),
            load("results_malformed_row.html"),
            "<html><body>Hello</body></html>",
        ],
        ids=["access-denied", "malformed-row", "unrelated-page"],
    )
    async def test_unreadable_supplied_page_is_422(
        self, client: httpx.AsyncClient, source: FakeLottoResultSource, html: str
    ) -> None:
        response = await client.post(URL, json=body(results_html=html))

        assert response.status_code == 422
        assert response.headers["content-type"] == PROBLEM
        assert error_fields(response) == {"results_html"}
        assert source.calls == []
