"""HTTP request and response schemas for items."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from rcad_tools.domain.items.value_objects import DESCRIPTION_MAX_LENGTH, NAME_MAX_LENGTH

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=NAME_MAX_LENGTH)
]
Price = Annotated[
    Decimal,
    Field(ge=0, max_digits=12, decimal_places=2, examples=["9.99"], allow_inf_nan=False),
]
Description = Annotated[str, Field(max_length=DESCRIPTION_MAX_LENGTH)]


class ItemCreate(BaseModel):
    """Body of ``POST /items``."""

    name: Name
    price: Price
    description: Description | None = None


class ItemUpdate(BaseModel):
    """Body of ``PATCH /items/{id}``. Omitted fields stay unchanged."""

    name: Name | None = None
    price: Price | None = None
    description: Description | None = None

    @field_validator("name", "price", mode="before")
    @classmethod
    def _not_null(cls, value: Any) -> Any:
        # Only reached when the client sent the field; explicit null is invalid
        # because name and price are required attributes of an item.
        if value is None:
            msg = "must not be null"
            raise ValueError(msg)
        return value


class ItemResponse(BaseModel):
    """An item as returned by the API. ``price`` is serialized as a string."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    price: Decimal
    created_at: datetime
    updated_at: datetime


class ItemPageResponse(BaseModel):
    """A page of items."""

    model_config = ConfigDict(from_attributes=True)

    items: list[ItemResponse]
    total: int
    limit: int
    offset: int
