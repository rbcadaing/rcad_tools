"""HTTP request and response schemas for the lotto check."""

from datetime import date
from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field, StrictInt

RESULTS_HTML_MAX_LENGTH: Final = 5_000_000


class LottoCheckRequest(BaseModel):
    """Body of ``POST /lotto/check``.

    Count, distinctness and the 1-58 range of ``combination``, and the date
    range rules, are checked by the domain so they hold for every caller.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "start_date": "2026-11-01",
                    "end_date": "2026-11-30",
                    "combination": [5, 12, 23, 34, 45, 56],
                }
            ]
        }
    )

    start_date: date
    end_date: date
    combination: list[StrictInt] = Field(
        description="Exactly 6 distinct numbers from 1 to 58, in any order."
    )
    results_html: Annotated[str, Field(max_length=RESULTS_HTML_MAX_LENGTH)] | None = Field(
        default=None,
        description=(
            "Optional PCSO lotto results page saved from your own browser. When given, it is"
            " checked instead of fetching results from pcso.gov.ph."
        ),
    )


class DrawHitResponse(BaseModel):
    """A draw the combination matched."""

    model_config = ConfigDict(from_attributes=True)

    game: str = Field(examples=["Ultra Lotto 6/58"])
    draw_date: date
    winning_numbers: list[int] = Field(description="As PCSO lists them.")
    matched_numbers: list[int] = Field(description="Ascending.")
    match_count: int


class LottoCheckResponse(BaseModel):
    """The outcome of a check. Hits are newest first, then 6/58 down to 6/42."""

    model_config = ConfigDict(from_attributes=True)

    start_date: date
    end_date: date
    combination: list[int] = Field(description="The checked numbers, ascending.")
    draws_checked: int = Field(description="6-number draws found in the date range.")
    hits: list[DrawHitResponse]
