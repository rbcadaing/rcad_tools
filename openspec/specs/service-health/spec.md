# service-health Specification

## Purpose

Lets orchestrators, load balancers and operators tell whether the service process is alive and whether it is ready to serve traffic, including its database dependency.

## Requirements

### Requirement: Liveness endpoint
The service SHALL expose `GET /health/live` that returns HTTP 200 with body `{"status": "ok"}` whenever the process can handle HTTP requests, without touching any external dependency.

#### Scenario: Process is running
- **WHEN** a client sends `GET /health/live`
- **THEN** the response status is 200 and the body is `{"status": "ok"}`

#### Scenario: Database is unavailable
- **GIVEN** the database cannot be reached
- **WHEN** a client sends `GET /health/live`
- **THEN** the response status is still 200

### Requirement: Readiness endpoint
The service SHALL expose `GET /health/ready` that verifies the database answers a trivial query and reports per-dependency results, returning 200 when all checks pass and 503 when any check fails.

#### Scenario: All dependencies available
- **WHEN** a client sends `GET /health/ready` and the database responds
- **THEN** the response status is 200 and the body is `{"status": "ok", "checks": {"database": "ok"}}`

#### Scenario: Database unavailable
- **GIVEN** the database cannot be reached
- **WHEN** a client sends `GET /health/ready`
- **THEN** the response status is 503 and the body is `{"status": "unavailable", "checks": {"database": "unavailable"}}`

### Requirement: Health endpoints are unversioned and unauthenticated
Health endpoints SHALL live outside the versioned `/api/v1` prefix, require no credentials, and be excluded from the access log to avoid noise from frequent probes.

#### Scenario: Probe without credentials
- **WHEN** a client without any credentials sends `GET /health/live`
- **THEN** the response status is 200

#### Scenario: Probes are not access-logged
- **WHEN** a client sends `GET /health/ready`
- **THEN** no access-log entry is emitted for that request
