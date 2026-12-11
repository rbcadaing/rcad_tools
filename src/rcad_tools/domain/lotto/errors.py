"""Lotto-specific domain errors. Details are fixed text, never upstream content."""

from rcad_tools.domain.errors import UpstreamError, UpstreamTimeoutError


class LottoSourceUnavailableError(UpstreamError):
    """The results source refused the request or answered with an error."""

    code = "lotto_source_unavailable"
    title = "Lotto results source unavailable"

    def __init__(self) -> None:
        super().__init__("The lotto results source could not be reached. Try again later.")


class LottoSourceTimeoutError(UpstreamTimeoutError):
    """The results source did not answer within the configured timeout."""

    code = "lotto_source_timeout"
    title = "Lotto results source timed out"

    def __init__(self) -> None:
        super().__init__("The lotto results source did not respond in time. Try again later.")


class LottoResultsUnreadableError(UpstreamError):
    """The results source answered, but its content could not be understood."""

    code = "lotto_results_unreadable"
    title = "Lotto results could not be read"

    def __init__(self) -> None:
        super().__init__("The lotto results page could not be read.")
