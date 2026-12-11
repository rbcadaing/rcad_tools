# item-catalog Specification

## Purpose

Lets API clients manage a catalog of items through a versioned REST resource; it also serves as the reference vertical slice that future features copy.

## Requirements

### Requirement: Item data model
An item SHALL have a server-generated UUID `id`, a `name` (1–100 characters after trimming, unique case-insensitively), an optional `description` (at most 1000 characters), a `price` (decimal ≥ 0 with at most 2 fractional digits, serialized as a string), and server-managed UTC `created_at` and `updated_at` timestamps in ISO 8601.

#### Scenario: Item representation
- **WHEN** any item endpoint returns an item
- **THEN** the body contains exactly `id`, `name`, `description`, `price`, `created_at`, and `updated_at`, with `price` as a string such as `"9.99"`

### Requirement: Create item
The service SHALL accept `POST /api/v1/items` with `name`, optional `description`, and `price`, persist a new item, and return 201 with the item and a `Location` header pointing to `/api/v1/items/{id}`.

#### Scenario: Valid item created
- **WHEN** a client posts `{"name": "Widget", "price": "9.99"}`
- **THEN** the response status is 201, the body contains the new item with a generated `id` and `description` of null, and `Location` is `/api/v1/items/{id}`

#### Scenario: Invalid payload rejected
- **WHEN** a client posts `{"name": "", "price": "-1"}`
- **THEN** the response status is 422 and nothing is persisted

#### Scenario: Duplicate name rejected
- **GIVEN** an item named "Widget" exists
- **WHEN** a client posts an item named "widget"
- **THEN** the response status is 409 and nothing is persisted

### Requirement: Retrieve item
The service SHALL return an item by id from `GET /api/v1/items/{id}`.

#### Scenario: Existing item
- **WHEN** a client requests the id of an existing item
- **THEN** the response status is 200 and the body is that item

#### Scenario: Unknown item
- **WHEN** a client requests a well-formed UUID that matches no item
- **THEN** the response status is 404

#### Scenario: Malformed id
- **WHEN** a client requests `/api/v1/items/not-a-uuid`
- **THEN** the response status is 422

### Requirement: List items with pagination
`GET /api/v1/items` SHALL return items ordered by `created_at` then `id` ascending, paginated by `limit` (1–100, default 20) and `offset` (≥ 0, default 0), in a body of shape `{"items": [...], "total": n, "limit": l, "offset": o}`.

#### Scenario: Default page
- **GIVEN** 25 items exist
- **WHEN** a client sends `GET /api/v1/items`
- **THEN** the response status is 200, `items` holds the first 20, `total` is 25, `limit` is 20, and `offset` is 0

#### Scenario: Page past the end
- **GIVEN** 5 items exist
- **WHEN** a client sends `GET /api/v1/items?offset=10`
- **THEN** the response status is 200, `items` is empty, and `total` is 5

#### Scenario: Limit out of range
- **WHEN** a client sends `GET /api/v1/items?limit=500`
- **THEN** the response status is 422

### Requirement: Update item
`PATCH /api/v1/items/{id}` SHALL apply only the supplied fields under the same validation and uniqueness rules as creation, refresh `updated_at`, and return 200 with the updated item.

#### Scenario: Partial update
- **GIVEN** an item with price "9.99"
- **WHEN** a client patches `{"price": "12.50"}`
- **THEN** the response status is 200, `price` is "12.50", other fields are unchanged, and `updated_at` is later than before

#### Scenario: Update unknown item
- **WHEN** a client patches an id that matches no item
- **THEN** the response status is 404

#### Scenario: Rename to an existing name
- **GIVEN** items named "A" and "B" exist
- **WHEN** a client patches item "B" with `{"name": "a"}`
- **THEN** the response status is 409 and item "B" is unchanged

### Requirement: Delete item
`DELETE /api/v1/items/{id}` SHALL remove the item and return 204 with no body.

#### Scenario: Delete existing item
- **WHEN** a client deletes an existing item
- **THEN** the response status is 204 and a subsequent `GET` for that id returns 404

#### Scenario: Delete unknown item
- **WHEN** a client deletes an id that matches no item
- **THEN** the response status is 404

### Requirement: Data persists across restarts
Items SHALL be stored durably so they remain available after the service restarts.

#### Scenario: Restart
- **GIVEN** an item was created
- **WHEN** the service is stopped and started again against the same data store
- **THEN** `GET /api/v1/items/{id}` returns that item
