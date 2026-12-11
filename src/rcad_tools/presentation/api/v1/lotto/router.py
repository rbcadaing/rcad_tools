"""``/api/v1/lotto`` endpoints. Thin: translate HTTP to use cases and back."""

from typing import Annotated

from fastapi import APIRouter, Depends

from rcad_tools.application.lotto.dto import CheckLottoCommand
from rcad_tools.application.lotto.use_cases import CheckLottoCombination
from rcad_tools.presentation.api.v1.lotto.schemas import LottoCheckRequest, LottoCheckResponse
from rcad_tools.presentation.deps import get_check_lotto_combination

router = APIRouter(prefix="/lotto", tags=["lotto"])


@router.post(
    "/check",
    responses={
        422: {"description": "Invalid input or unreadable results_html (problem details)"},
        502: {"description": "PCSO refused the request or its page was unreadable"},
        504: {"description": "PCSO did not respond in time"},
    },
)
async def check_lotto_combination(
    body: LottoCheckRequest,
    use_case: Annotated[CheckLottoCombination, Depends(get_check_lotto_combination)],
) -> LottoCheckResponse:
    """Check one combination against PCSO 6-number game draws in a date range.

    Lists every Ultra Lotto 6/58, Grand Lotto 6/55, Superlotto 6/49,
    Megalotto 6/45 and Lotto 6/42 draw that shares at least one number with the
    combination. Results are fetched live from pcso.gov.ph unless
    ``results_html`` is supplied.
    """
    view = await use_case.execute(
        CheckLottoCommand(
            start_date=body.start_date,
            end_date=body.end_date,
            combination=body.combination,
            results_html=body.results_html,
        )
    )
    return LottoCheckResponse.model_validate(view)
