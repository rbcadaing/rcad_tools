"""``/api/v1/items`` endpoints. Thin: translate HTTP to use cases and back."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status

from rcad_tools.application.items.dto import CreateItemCommand, UpdateItemCommand
from rcad_tools.application.items.use_cases import (
    MAX_PAGE_SIZE,
    CreateItem,
    DeleteItem,
    GetItem,
    ListItems,
    UpdateItem,
)
from rcad_tools.presentation.api.v1.items.schemas import (
    ItemCreate,
    ItemPageResponse,
    ItemResponse,
    ItemUpdate,
)
from rcad_tools.presentation.deps import (
    get_create_item,
    get_delete_item,
    get_get_item,
    get_list_items,
    get_update_item,
)

router = APIRouter(prefix="/items", tags=["items"])

PROBLEM_RESPONSES: dict[int | str, dict[str, str]] = {
    status.HTTP_404_NOT_FOUND: {"description": "Item not found (problem details)"},
    status.HTTP_409_CONFLICT: {"description": "Name already in use (problem details)"},
    status.HTTP_422_UNPROCESSABLE_CONTENT: {"description": "Invalid input (problem details)"},
}


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    responses={k: PROBLEM_RESPONSES[k] for k in (409, 422)},
)
async def create_item(
    body: ItemCreate,
    request: Request,
    response: Response,
    use_case: Annotated[CreateItem, Depends(get_create_item)],
) -> ItemResponse:
    """Create an item."""
    item = await use_case.execute(
        CreateItemCommand(name=body.name, price=body.price, description=body.description)
    )
    response.headers["Location"] = request.app.url_path_for("get_item", item_id=str(item.id))
    return ItemResponse.model_validate(item)


@router.get("", responses={422: PROBLEM_RESPONSES[422]})
async def list_items(
    use_case: Annotated[ListItems, Depends(get_list_items)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ItemPageResponse:
    """List items in creation order."""
    return ItemPageResponse.model_validate(await use_case.execute(limit=limit, offset=offset))


@router.get("/{item_id}", name="get_item", responses={k: PROBLEM_RESPONSES[k] for k in (404, 422)})
async def get_item(
    item_id: UUID, use_case: Annotated[GetItem, Depends(get_get_item)]
) -> ItemResponse:
    """Fetch one item."""
    return ItemResponse.model_validate(await use_case.execute(item_id))


@router.patch("/{item_id}", responses=PROBLEM_RESPONSES)
async def update_item(
    item_id: UUID,
    body: ItemUpdate,
    use_case: Annotated[UpdateItem, Depends(get_update_item)],
) -> ItemResponse:
    """Update the supplied fields of an item."""
    item = await use_case.execute(
        UpdateItemCommand(
            item_id=item_id,
            name=body.name,
            price=body.price,
            description=body.description,
            update_description="description" in body.model_fields_set,
        )
    )
    return ItemResponse.model_validate(item)


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={k: PROBLEM_RESPONSES[k] for k in (404, 422)},
)
async def delete_item(
    item_id: UUID, use_case: Annotated[DeleteItem, Depends(get_delete_item)]
) -> Response:
    """Delete an item."""
    await use_case.execute(item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
