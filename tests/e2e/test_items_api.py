"""Scenarios from specs/item-catalog, exercised through HTTP."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI

from rcad_tools.infrastructure.settings import Settings
from rcad_tools.main import create_app
from rcad_tools.presentation.deps import get_clock
from tests.fakes import FixedClock

ITEMS = "/api/v1/items"
ITEM_FIELDS = {"id", "name", "description", "price", "created_at", "updated_at"}


async def create(client: httpx.AsyncClient, **body: Any) -> dict[str, Any]:
    payload = {"name": "Widget", "price": "9.99"} | body
    response = await client.post(ITEMS, json=payload)
    assert response.status_code == 201, response.text
    return dict(response.json())


class TestItemRepresentation:
    async def test_exact_fields_and_string_price(self, client: httpx.AsyncClient) -> None:
        item = await create(client, price="12.5")

        assert set(item) == ITEM_FIELDS
        assert item["price"] == "12.50"
        UUID(item["id"])
        for key in ("created_at", "updated_at"):
            assert datetime.fromisoformat(item[key]).utcoffset() is not None


class TestCreateItem:
    async def test_valid_item_created(self, client: httpx.AsyncClient) -> None:
        response = await client.post(ITEMS, json={"name": "Widget", "price": "9.99"})

        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "Widget"
        assert body["description"] is None
        assert response.headers["location"] == f"{ITEMS}/{body['id']}"

    async def test_numeric_price_is_accepted(self, client: httpx.AsyncClient) -> None:
        item = await create(client, price=3)

        assert item["price"] == "3.00"

    async def test_invalid_payload_rejected_and_nothing_persisted(
        self, client: httpx.AsyncClient
    ) -> None:
        response = await client.post(ITEMS, json={"name": "", "price": "-1"})

        assert response.status_code == 422
        assert {e["field"] for e in response.json()["errors"]} == {"name", "price"}
        assert (await client.get(ITEMS)).json()["total"] == 0

    @pytest.mark.parametrize(
        "body",
        [
            {"name": "   ", "price": "1"},
            {"name": "x" * 101, "price": "1"},
            {"name": "x", "price": "1.999"},
            {"name": "x", "price": "NaN"},
            {"name": "x", "price": "1", "description": "d" * 1001},
            {"price": "1"},
            {"name": "x"},
        ],
    )
    async def test_field_rules(self, client: httpx.AsyncClient, body: dict[str, Any]) -> None:
        assert (await client.post(ITEMS, json=body)).status_code == 422

    async def test_duplicate_name_rejected_case_insensitively(
        self, client: httpx.AsyncClient
    ) -> None:
        await create(client, name="Widget")

        response = await client.post(ITEMS, json={"name": "widget", "price": "1"})

        assert response.status_code == 409
        assert "name" in response.json()["detail"]
        assert (await client.get(ITEMS)).json()["total"] == 1


class TestRetrieveItem:
    async def test_existing_item(self, client: httpx.AsyncClient) -> None:
        item = await create(client)

        response = await client.get(f"{ITEMS}/{item['id']}")

        assert response.status_code == 200
        assert response.json() == item

    async def test_unknown_item(self, client: httpx.AsyncClient) -> None:
        response = await client.get(f"{ITEMS}/{uuid4()}")

        assert response.status_code == 404
        assert response.headers["content-type"] == "application/problem+json"

    async def test_malformed_id(self, client: httpx.AsyncClient) -> None:
        response = await client.get(f"{ITEMS}/not-a-uuid")

        assert response.status_code == 422


class TestListItems:
    async def test_default_page(self, client: httpx.AsyncClient) -> None:
        created = [await create(client, name=f"item-{i:02}") for i in range(25)]

        response = await client.get(ITEMS)

        assert response.status_code == 200
        body = response.json()
        assert [i["id"] for i in body["items"]] == [i["id"] for i in created[:20]]
        assert (body["total"], body["limit"], body["offset"]) == (25, 20, 0)

    async def test_page_past_the_end(self, client: httpx.AsyncClient) -> None:
        for i in range(5):
            await create(client, name=f"item-{i}")

        body = (await client.get(ITEMS, params={"offset": 10})).json()

        assert body["items"] == []
        assert body["total"] == 5

    @pytest.mark.parametrize("params", [{"limit": 500}, {"limit": 0}, {"offset": -1}])
    async def test_out_of_range_params(
        self, client: httpx.AsyncClient, params: dict[str, int]
    ) -> None:
        assert (await client.get(ITEMS, params=params)).status_code == 422


class TestUpdateItem:
    @pytest.fixture
    def clock(self) -> FixedClock:
        return FixedClock()

    @pytest.fixture
    def app(self, app: FastAPI, clock: FixedClock) -> FastAPI:
        app.dependency_overrides[get_clock] = lambda: clock
        return app

    async def test_partial_update(self, client: httpx.AsyncClient, clock: FixedClock) -> None:
        item = await create(client, description="keep me")
        clock.advance(60)

        response = await client.patch(f"{ITEMS}/{item['id']}", json={"price": "12.50"})

        assert response.status_code == 200
        updated = response.json()
        assert updated["price"] == "12.50"
        assert {k: updated[k] for k in ("name", "description", "created_at")} == {
            k: item[k] for k in ("name", "description", "created_at")
        }
        assert datetime.fromisoformat(updated["updated_at"]) > datetime.fromisoformat(
            item["updated_at"]
        )

    async def test_description_can_be_cleared(self, client: httpx.AsyncClient) -> None:
        item = await create(client, description="old")

        response = await client.patch(f"{ITEMS}/{item['id']}", json={"description": None})

        assert response.json()["description"] is None

    @pytest.mark.parametrize("body", [{"name": None}, {"price": None}, {"price": "-1"}])
    async def test_invalid_patch(self, client: httpx.AsyncClient, body: dict[str, Any]) -> None:
        item = await create(client)

        assert (await client.patch(f"{ITEMS}/{item['id']}", json=body)).status_code == 422

    async def test_update_unknown_item(self, client: httpx.AsyncClient) -> None:
        response = await client.patch(f"{ITEMS}/{uuid4()}", json={"name": "x"})

        assert response.status_code == 404

    async def test_rename_to_existing_name(self, client: httpx.AsyncClient) -> None:
        await create(client, name="A")
        b = await create(client, name="B")

        response = await client.patch(f"{ITEMS}/{b['id']}", json={"name": "a"})

        assert response.status_code == 409
        assert (await client.get(f"{ITEMS}/{b['id']}")).json() == b


class TestDeleteItem:
    async def test_delete_existing_item(self, client: httpx.AsyncClient) -> None:
        item = await create(client)

        response = await client.delete(f"{ITEMS}/{item['id']}")

        assert response.status_code == 204
        assert response.content == b""
        assert (await client.get(f"{ITEMS}/{item['id']}")).status_code == 404

    async def test_delete_unknown_item(self, client: httpx.AsyncClient) -> None:
        assert (await client.delete(f"{ITEMS}/{uuid4()}")).status_code == 404


async def test_data_persists_across_restart(settings: Settings) -> None:
    async def run(app: FastAPI, method: str, url: str, **kw: Any) -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=transport, base_url="http://testserver") as c,
        ):
            return await c.request(method, url, **kw)

    created = await run(create_app(settings), "POST", ITEMS, json={"name": "Keep", "price": "1"})
    item_id = created.json()["id"]

    after_restart = await run(create_app(settings), "GET", f"{ITEMS}/{item_id}")

    assert after_restart.status_code == 200
    assert after_restart.json() == created.json()
