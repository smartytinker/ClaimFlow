# ClaimFlow Architecture

## Goals

- Keep HTTP handling, business rules and persistence independent and testable.
- Make security and auditability explicit parts of the design, not add-ons.
- Use a small, conventional stack that is easy to run locally.

## Layering

```
HTTP request
    │
    ▼
API routes (app/api/routes)        parse input via Pydantic, enforce authorization
    │
    ▼
Services (app/services)            business rules, workflow, transactions, audit
    │
    ▼
Repositories (app/repositories)    SQLAlchemy queries and persistence
    │
    ▼
Database (PostgreSQL)
```

Rules that keep the layers honest:

1. Routes do not contain business rules and do not commit transactions.
2. Services do not depend on FastAPI request objects; they receive plain
   arguments plus the current user where needed.
3. Repositories never commit; they flush or return entities.
4. Cross-cutting concerns (configuration, logging, exceptions, security
   primitives) live in `app/core`.
5. Schemas in `app/schemas` define the public contract; ORM models are never
   returned directly.

## Current foundation (Phase 1)

- `app/main.py` builds the FastAPI application, registers exception handlers
  and mounts the health router plus an (empty) versioned API router.
- `app/core/config.py` defines `Settings` (pydantic-settings). Environment
  variables override `.env`. One cached settings instance is shared with
  Alembic.
- `app/db/session.py` creates the SQLAlchemy engine and request-scoped
  sessions. `pool_pre_ping` makes the pool resilient to restarts.
- `app/db/base.py` declares the ORM base and deterministic constraint naming,
  required for reliable migrations and downgrades.
- `alembic/` reads its URL from application settings. Revision `0001` is an
  empty baseline that initializes `alembic_version`.

### Why synchronous SQLAlchemy

The workload is transactional CRUD and aggregation, not high-concurrency
streaming. Sync sessions with FastAPI's threadpool are simpler to reason
about, give clear transaction boundaries, and avoid async/sync driver
duplication in tests and Alembic. If profiling later shows the threadpool is a
bottleneck, the repository boundary allows an async migration without changing
routes or business rules.

### Error handling

Expected failures raise `AppError` subclasses, mapped to a stable envelope:

```json
{"error": {"code": "not_found", "message": "...", "details": {}}}
```

Unexpected exceptions are logged with full context and returned as a generic
500, so tracebacks and driver messages never reach clients. Domain-specific
errors (`ValidationError`, `TransitionError`, `ForbiddenError`, ...) are added
with the features that need them.

### Configuration and secrets

Configuration is environment-driven. `.env` is for local development only and
is git-ignored. `.env.example` documents every variable with harmless
placeholders. Passwords are never stored in plain text; authentication
primitives arrive in Phase 3.

## Request flow example (planned, Phase 5)

`POST /api/v1/claims/{id}/transition`

1. Route validates the request body and resolves the authenticated user.
2. `WorkflowService` loads the claim, authorizes the role, validates the
   transition using the state machine, then updates the claim, appends status
   history and writes an audit record.
3. All three writes are committed in one transaction. Any failure rolls the
   whole operation back.
4. The route maps the result to a response schema.

## Health checks

- `/health` is liveness only. It must not fail because a dependency is down.
- `/health/ready` executes `SELECT 1`. A failure returns 503 without exposing
  database details.

## Testing strategy

- Unit tests cover configuration and, in later phases, pure business rules
  (state machine, duplicate scoring, assignment ordering) without a database.
- Integration tests exercise HTTP endpoints against PostgreSQL.
- Test data uses an isolated database/configuration; tests never mutate
  development data.

## Deferred to later phases

Authentication/JWT, domain models and migrations, claim workflow, duplicate
detection, reviewer assignment, audit trail, reporting, structured request
logging and rate limiting. Each is documented when implemented.
