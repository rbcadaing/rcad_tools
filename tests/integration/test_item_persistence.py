"""SQLAlchemy item repository and unit of work against real SQLite."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy.exc import StatementError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rcad_tools.domain.items.entities import Item
from rcad_tools.domain.items.errors import ItemNameConflictError
from rcad_tools.domain.items.value_objects import ItemName, Money
from rcad_tools.infrastructure.persistence.unit_of_work import SqlAlchemyUnitOfWork

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
SessionFactory = async_sessionmaker[AsyncSession]


def make_item(name: str = "Widget", *, at: datetime = T0, price: str = "9.99") -> Item:
    return Item.create(name=ItemName(name), price=Money(Decimal(price)), description=None, now=at)


@pytest.fixture
def uow(session_factory: SessionFactory) -> SqlAlchemyUnitOfWork:
    return SqlAlchemyUnitOfWork(session_factory)


async def _store(uow: SqlAlchemyUnitOfWork, *items: Item) -> None:
    async with uow:
        for item in items:
            await uow.items.add(item)
        await uow.commit()


async def test_round_trip_preserves_every_field(uow: SqlAlchemyUnitOfWork) -> None:
    item = make_item(price="12.50")
    item.describe("Shiny", now=T0)
    await _store(uow, item)

    async with uow:
        loaded = await uow.items.get(item.id)

    assert loaded == item
    assert loaded is not None
    assert loaded.created_at.tzinfo is UTC
    assert loaded.price.amount == Decimal("12.50")


async def test_get_unknown_returns_none(uow: SqlAlchemyUnitOfWork) -> None:
    async with uow:
        assert await uow.items.get(uuid4()) is None


async def test_get_by_name_is_case_insensitive(uow: SqlAlchemyUnitOfWork) -> None:
    item = make_item("Widget")
    await _store(uow, item)

    async with uow:
        found = await uow.items.get_by_name(ItemName("wIDGET"))
        missing = await uow.items.get_by_name(ItemName("Gadget"))

    assert found is not None
    assert found.id == item.id
    assert missing is None


async def test_list_orders_by_created_at_then_id_and_counts(uow: SqlAlchemyUnitOfWork) -> None:
    later = make_item("later", at=T0 + timedelta(seconds=5))
    same_time = sorted(
        [make_item("tie-a", at=T0), make_item("tie-b", at=T0)], key=lambda i: str(i.id)
    )
    await _store(uow, later, *same_time)

    async with uow:
        everything, total = await uow.items.list_page(limit=10, offset=0)
        second_page, _ = await uow.items.list_page(limit=2, offset=2)
        past_end, total_past_end = await uow.items.list_page(limit=10, offset=10)

    assert [i.id for i in everything] == [same_time[0].id, same_time[1].id, later.id]
    assert total == 3
    assert [i.id for i in second_page] == [later.id]
    assert list(past_end) == []
    assert total_past_end == 3


async def test_update_persists_changes(uow: SqlAlchemyUnitOfWork) -> None:
    item = make_item()
    await _store(uow, item)
    later = T0 + timedelta(minutes=1)

    async with uow:
        loaded = await uow.items.get(item.id)
        assert loaded is not None
        loaded.rename(ItemName("Gadget"), now=later)
        loaded.reprice(Money(Decimal("1.00")), now=later)
        await uow.items.update(loaded)
        await uow.commit()

    async with uow:
        reloaded = await uow.items.get(item.id)
    assert reloaded is not None
    assert (reloaded.name.value, reloaded.price.amount, reloaded.updated_at) == (
        "Gadget",
        Decimal("1.00"),
        later,
    )


async def test_delete_removes_row(uow: SqlAlchemyUnitOfWork) -> None:
    item = make_item()
    await _store(uow, item)

    async with uow:
        await uow.items.delete(item)
        await uow.commit()

    async with uow:
        assert await uow.items.get(item.id) is None


async def test_unique_index_is_the_backstop_for_names(uow: SqlAlchemyUnitOfWork) -> None:
    """Two writers that both passed the pre-check: the index still rejects one."""
    await _store(uow, make_item("Widget"))

    async with uow:
        with pytest.raises(ItemNameConflictError):
            await uow.items.add(make_item("WIDGET"))


async def test_rename_into_existing_name_hits_index(uow: SqlAlchemyUnitOfWork) -> None:
    a, b = make_item("A"), make_item("B")
    await _store(uow, a, b)

    async with uow:
        b.rename(ItemName("a"), now=T0)
        with pytest.raises(ItemNameConflictError):
            await uow.items.update(b)


async def test_leaving_without_commit_discards_changes(uow: SqlAlchemyUnitOfWork) -> None:
    item = make_item()
    async with uow:
        await uow.items.add(item)

    async with uow:
        assert await uow.items.get(item.id) is None


async def test_explicit_rollback_discards_changes(uow: SqlAlchemyUnitOfWork) -> None:
    item = make_item()
    async with uow:
        await uow.items.add(item)
        await uow.rollback()
        assert await uow.items.get(item.id) is None


async def test_uow_requires_context_manager(uow: SqlAlchemyUnitOfWork) -> None:
    with pytest.raises(RuntimeError, match="outside 'async with'"):
        await uow.commit()


async def test_naive_datetimes_are_rejected(uow: SqlAlchemyUnitOfWork) -> None:
    item = make_item(at=datetime(2026, 1, 1))  # noqa: DTZ001 - deliberately naive
    async with uow:
        with pytest.raises(StatementError, match="naive datetimes"):
            await uow.items.add(item)
