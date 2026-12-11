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
from rcad_tools.application.unit_of_work import UnitOfWork
from rcad_tools.domain.clock import Clock
from rcad_tools.infrastructure.clock import SystemClock
from rcad_tools.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork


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
