# request-observability Specification

## Purpose

Makes every request traceable from client to logs: correlation IDs, structured access and application logs, and opt-in distributed tracing.

## Requirements

### Requirement: Request correlation ID
The service SHALL echo a client-supplied `X-Request-ID` header when it is 1–128 visible ASCII characters, otherwise generate a new UUID, and return the ID in the `X-Request-ID` response header of every response, including errors.

#### Scenario: Client supplies an ID
- **WHEN** a client sends a request with `X-Request-ID: abc-123`
- **THEN** the response carries `X-Request-ID: abc-123`

#### Scenario: No ID supplied
- **WHEN** a client sends a request without `X-Request-ID`
- **THEN** the response carries a newly generated UUID in `X-Request-ID`

#### Scenario: Invalid ID replaced
- **WHEN** a client sends an `X-Request-ID` longer than 128 characters
- **THEN** the response carries a newly generated UUID instead

### Requirement: Structured logs carry the request ID
All log records emitted while handling a request SHALL include its `request_id`. Logs SHALL be JSON lines when the log format is `json` and human-readable when it is `console`.

#### Scenario: Application log during a request
- **GIVEN** the log format is `json`
- **WHEN** a request causes an application log entry
- **THEN** that entry is a single JSON object containing `timestamp`, `level`, `event`, and the request's `request_id`

### Requirement: Access log
The service SHALL emit one access-log entry per non-health request containing method, path, status code, duration in milliseconds, and request ID.

#### Scenario: Successful request logged
- **WHEN** a client sends `GET /api/v1/items`
- **THEN** exactly one access-log entry is emitted with `method` GET, `path` `/api/v1/items`, `status` 200, a numeric `duration_ms`, and the `request_id`

### Requirement: Optional tracing
Distributed tracing SHALL be disabled by default and, when enabled by configuration, SHALL export spans for incoming requests to the configured OTLP endpoint without changing any API response.

#### Scenario: Tracing disabled by default
- **GIVEN** no tracing configuration is set
- **WHEN** the service starts and handles requests
- **THEN** no spans are exported and no tracing dependencies are required

#### Scenario: Tracing enabled
- **GIVEN** tracing is enabled with an OTLP endpoint configured
- **WHEN** a client sends a request
- **THEN** a span for that request is exported and the response is identical to the untraced case
