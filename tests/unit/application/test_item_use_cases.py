from decimal import Decimal
from uuid import uuid4

import pytest

from rcad_tools.application.items.dto import CreateItemCommand, ItemView, UpdateItemCommand
from rcad_tools.application.items.use_cases import (
    CreateItem,
    DeleteItem,
    GetItem,
    ListItems,
    UpdateItem,
)
from rcad_tools.domain.errors import DomainValidationError
from rcad_tools.domain.items.errors import ItemNameConflictError, ItemNotFoundError
from tests.fakes import FakeUnitOfWork, FixedClock


@pytest.fixture
def uow() -> FakeUnitOfWork:
    return FakeUnitOfWork()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock()


async def _create(
    uow: FakeUnitOfWork, clock: FixedClock, name: str = "Widget", price: str = "9.99"
) -> ItemView:
    clock.advance()
    return await CreateItem(uow, clock).execute(CreateItemCommand(name=name, price=Decimal(price)))


class TestCreateItem:
    async def test_creates_and_commits(self, uow: FakeUnitOfWork, clock: FixedClock) -> None:
        view = await _create(uow, clock, name="  Widget ")

        assert view.name == "Widget"
        assert view.price == Decimal("9.99")
        assert view.description is None
        assert view.created_at == view.updated_at == clock.now()
        assert uow.commits == 1
        assert view.id in uow.committed

    async def test_duplicate_name_case_insensitive(
        self, uow: FakeUnitOfWork, clock: FixedClock
    ) -> None:
        await _create(uow, clock, name="Widget")

        with pytest.raises(ItemNameConflictError):
            await _create(uow, clock, name="wIdGeT")
        assert len(uow.committed) == 1

    async def test_invalid_input_persists_nothing(
        self, uow: FakeUnitOfWork, clock: FixedClock
    ) -> None:
        with pytest.raises(DomainValidationError):
            await _create(uow, clock, price="-1")
        assert uow.commits == 0


class TestGetItem:
    async def test_returns_item(self, uow: FakeUnitOfWork, clock: FixedClock) -> None:
        created = await _create(uow, clock)

        assert await GetItem(uow).execute(created.id) == created

    async def test_not_found(self, uow: FakeUnitOfWork) -> None:
        with pytest.raises(ItemNotFoundError):
            await GetItem(uow).execute(uuid4())


class TestListItems:
    async def test_pages_in_creation_order(self, uow: FakeUnitOfWork, clock: FixedClock) -> None:
        names = [f"item-{i}" for i in range(5)]
        for name in names:
            await _create(uow, clock, name=name)

        page = await ListItems(uow).execute(limit=2, offset=1)

        assert [i.name for i in page.items] == names[1:3]
        assert (page.total, page.limit, page.offset) == (5, 2, 1)

    async def test_page_past_end_is_empty(self, uow: FakeUnitOfWork, clock: FixedClock) -> None:
        await _create(uow, clock)

        page = await ListItems(uow).execute(limit=20, offset=10)

        assert page.items == []
        assert page.total == 1

    @pytest.mark.parametrize(("limit", "offset"), [(0, 0), (101, 0), (10, -1)])
    async def test_rejects_out_of_range(self, uow: FakeUnitOfWork, limit: int, offset: int) -> None:
        with pytest.raises(DomainValidationError):
            await ListItems(uow).execute(limit=limit, offset=offset)


class TestUpdateItem:
    async def test_partial_update(self, uow: FakeUnitOfWork, clock: FixedClock) -> None:
        created = await _create(uow, clock)
        clock.advance()

        updated = await UpdateItem(uow, clock).execute(
            UpdateItemCommand(item_id=created.id, price=Decimal("12.50"))
        )

        assert updated.price == Decimal("12.50")
        assert updated.name == created.name
        assert updated.description == created.description
        assert updated.updated_at > created.updated_at
        assert updated.created_at == created.created_at

    async def test_set_and_clear_description(self, uow: FakeUnitOfWork, clock: FixedClock) -> None:
        created = await _create(uow, clock)
        update = UpdateItem(uow, clock)

        described = await update.execute(
            UpdateItemCommand(item_id=created.id, description="Shiny", update_description=True)
        )
        cleared = await update.execute(
            UpdateItemCommand(item_id=created.id, description=None, update_description=True)
        )

        assert described.description == "Shiny"
        assert cleared.description is None

    async def test_rename_to_own_name_in_other_case_is_allowed(
        self, uow: FakeUnitOfWork, clock: FixedClock
    ) -> None:
        created = await _create(uow, clock, name="Widget")

        updated = await UpdateItem(uow, clock).execute(
            UpdateItemCommand(item_id=created.id, name="WIDGET")
        )

        assert updated.name == "WIDGET"

    async def test_rename_to_existing_name_conflicts(
        self, uow: FakeUnitOfWork, clock: FixedClock
    ) -> None:
        await _create(uow, clock, name="A")
        b = await _create(uow, clock, name="B")

        with pytest.raises(ItemNameConflictError):
            await UpdateItem(uow, clock).execute(UpdateItemCommand(item_id=b.id, name="a"))
        assert uow.committed[b.id].name.value == "B"

    async def test_not_found(self, uow: FakeUnitOfWork, clock: FixedClock) -> None:
        with pytest.raises(ItemNotFoundError):
            await UpdateItem(uow, clock).execute(UpdateItemCommand(item_id=uuid4(), name="x"))


class TestDeleteItem:
    async def test_deletes(self, uow: FakeUnitOfWork, clock: FixedClock) -> None:
        created = await _create(uow, clock)

        await DeleteItem(uow).execute(created.id)

        assert created.id not in uow.committed
        with pytest.raises(ItemNotFoundError):
            await GetItem(uow).execute(created.id)

    async def test_not_found(self, uow: FakeUnitOfWork) -> None:
        with pytest.raises(ItemNotFoundError):
            await DeleteItem(uow).execute(uuid4())
