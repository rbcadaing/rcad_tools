"""Item-specific domain errors."""

from uuid import UUID

from rcad_tools.domain.errors import ConflictError, NotFoundError


class ItemNotFoundError(NotFoundError):
    """No item has the requested id."""

    code = "item_not_found"
    title = "Item not found"

    def __init__(self, item_id: UUID) -> None:
        super().__init__(f"Item '{item_id}' was not found.")
        self.item_id = item_id


class ItemNameConflictError(ConflictError):
    """Another item already uses this name (case-insensitively)."""

    code = "item_name_conflict"
    title = "Item name already in use"

    def __init__(self, name: str) -> None:
        super().__init__(f"An item with name '{name}' already exists.")
        self.name = name
