# api-error-responses Specification

## Purpose

Gives API clients one predictable, machine-readable error format and status-code mapping across every endpoint, so failures can be handled generically.

## Requirements

### Requirement: Problem details format
Every error response SHALL use RFC 9457 problem details with content type `application/problem+json` and fields `type`, `title`, `status`, `detail`, `instance` (the request path), and `request_id`.

#### Scenario: Not-found error body
- **WHEN** a client requests an item that does not exist
- **THEN** the response has content type `application/problem+json`, `status` 404, `instance` equal to the request path, and a `request_id` matching the `X-Request-ID` response header

### Requirement: Validation errors list offending fields
Request validation failures SHALL return 422 with an `errors` array where each entry gives the `field` location and a human-readable `message`.

#### Scenario: Multiple invalid fields
- **WHEN** a client posts an item with an empty `name` and a negative `price`
- **THEN** the response status is 422 and `errors` contains one entry for `name` and one for `price`

#### Scenario: Malformed JSON body
- **WHEN** a client posts a body that is not valid JSON, such as a number with a leading zero
- **THEN** the response status is 422 and `errors` contains one entry with `field` `body` and a `message` giving the line, column and character position and the parser's reason

#### Scenario: Leading zero in a JSON number
- **WHEN** a client posts a body containing a number written with a leading zero, such as `02`
- **THEN** the `message` says that numbers cannot have leading zeros and shows the corrected number, such as `2`

### Requirement: Business errors map to status codes
Missing resources SHALL map to 404 and uniqueness or state conflicts SHALL map to 409, each with a `detail` that describes the problem without exposing internals.

#### Scenario: Conflict
- **WHEN** a client creates an item whose name already exists
- **THEN** the response status is 409 and `detail` names the conflicting field

### Requirement: Unexpected errors are opaque
Unhandled errors SHALL return 500 with a generic `detail` and no stack trace, exception text, or SQL, while the full error is logged together with the request ID.

#### Scenario: Internal failure
- **GIVEN** an unexpected exception occurs while handling a request
- **WHEN** the response is returned
- **THEN** the status is 500, the body contains a generic message and the `request_id`, and the log contains the exception with the same `request_id`

### Requirement: Unknown routes and methods use the same format
Requests to unknown paths SHALL return 404 and unsupported methods SHALL return 405, both as problem details.

#### Scenario: Unknown path
- **WHEN** a client sends `GET /api/v1/does-not-exist`
- **THEN** the response status is 404 with content type `application/problem+json`
