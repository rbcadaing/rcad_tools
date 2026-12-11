"""Dependency providers: the composition root that binds ports to adapters."""

from typing import Annotated, cast

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rcad_tools.application.items.use_cases import (
    CreateItem,
    DeleteItem,
    GetItem,
    ListItems,
    UpdateItem,
)
from rcad_tools.application.lotto.use_cases import CheckLottoCombination
from rcad_tools.application.unit_of_work import UnitOfWork
from rcad_tools.domain.clock import Clock
from rcad_tools.domain.lotto.source import LottoResultSource, LottoResultsParser
from rcad_tools.infrastructure.clock import SystemClock
from rcad_tools.infrastructure.lotto.browser import PlaywrightBrowserManager
from rcad_tools.infrastructure.lotto.pcso_parser import PcsoResultsParser
from rcad_tools.infrastructure.lotto.pcso_source import PcsoResultSource
from rcad_tools.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork
from rcad_tools.infrastructure.settings import Settings


def get_settings(request: Request) -> Settings:
    """Settings the app was built with."""
    return cast("Settings", request.app.state.settings)


def get_browser(request: Request) -> PlaywrightBrowserManager:
    """Shared browser created in the app lifespan."""
    return cast("PlaywrightBrowserManager", request.app.state.browser)


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    """Session factory created in the app lifespan."""
    return cast("async_sessionmaker[AsyncSession]", request.app.state.session_factory)


def get_uow(
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> UnitOfWork:
    """A fresh unit of work per request."""
    return SqlAlchemyUnitOfWork(session_factory)


def get_clock() -> Clock:
    """Wall-clock time; override in tests for determinism."""
    return SystemClock()


UoWDep = Annotated[UnitOfWork, Depends(get_uow)]
ClockDep = Annotated[Clock, Depends(get_clock)]


def get_create_item(uow: UoWDep, clock: ClockDep) -> CreateItem:
    """Provide the CreateItem use case."""
    return CreateItem(uow, clock)


def get_get_item(uow: UoWDep) -> GetItem:
    """Provide the GetItem use case."""
    return GetItem(uow)


def get_list_items(uow: UoWDep) -> ListItems:
    """Provide the ListItems use case."""
    return ListItems(uow)


def get_update_item(uow: UoWDep, clock: ClockDep) -> UpdateItem:
    """Provide the UpdateItem use case."""
    return UpdateItem(uow, clock)


def get_delete_item(uow: UoWDep) -> DeleteItem:
    """Provide the DeleteItem use case."""
    return DeleteItem(uow)


SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_lotto_results_parser() -> LottoResultsParser:
    """Parser for PCSO results pages, live or supplied by the client."""
    return PcsoResultsParser()


ParserDep = Annotated[LottoResultsParser, Depends(get_lotto_results_parser)]


def get_lotto_result_source(
    browser: Annotated[PlaywrightBrowserManager, Depends(get_browser)],
    parser: ParserDep,
    settings: SettingsDep,
) -> LottoResultSource:
    """Live PCSO results; override in tests so they never reach pcso.gov.ph."""
    return PcsoResultSource(
        browser, parser, url=settings.pcso_url, timeout_seconds=settings.pcso_timeout_seconds
    )


def get_check_lotto_combination(
    source: Annotated[LottoResultSource, Depends(get_lotto_result_source)],
    parser: ParserDep,
    settings: SettingsDep,
) -> CheckLottoCombination:
    """Provide the CheckLottoCombination use case."""
    return CheckLottoCombination(source, parser, max_range_days=settings.lotto_max_range_days)
