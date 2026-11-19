# ClaimFlow Architecture

## Goals

ClaimFlow keeps HTTP concerns, business rules and persistence separate, makes
authorization and auditability explicit, and uses a small conventional stack
that runs locally with one command.

## Layering

```
HTTP request
    │
    ▼
API routes (app/api/routes)
    │  Pydantic validation, auth dependencies, HTTP status mapping
    ▼
Services (app/services)
    │  business rules, state machine, authorization scoping, transactions
    ▼
Repositories (app/repositories)
    │  SQLAlchemy selects/inserts/updates, no commits
    ▼
PostgreSQL
```

Rules that keep the layers honest:

1. Routes do not contain business rules and do not commit transactions.
2. Services do not depend on FastAPI request objects; they receive plain
   arguments and the authenticated `User`.
3. Repositories never commit; services decide transaction boundaries.
4. ORM models are never returned directly. Response schemas define the public
   contract and omit password hashes and internal fields.
5. Cross-cutting concerns live in `app/core`: settings, security, dependencies,
   logging, request IDs, middleware and exception types.
6. Pure decision logic (state machine, duplicate scoring) is isolated from I/O
   so it can be unit-tested without a database.

## Main components

| Component | Responsibility |
| --- | --- |
| `AuthService` | Registration, password verification, user activation |
| `CustomerService` | Customer records and role-scoped access |
| `PolicyService` | Policy CRUD, date rules, ownership scoping |
| `ClaimService` | Submit, validate, read/list/update, duplicate flagging |
| `WorkflowService` | Authorized, atomic status transitions |
| `StateMachine` | Allowed transitions; pure functions |
| `DuplicateDetectionService` | Candidate scoring and explanations |
| `AssignmentService` | Explicit/automatic assignment, workload choice |
| `ReviewerService` | Reviewer accounts and profiles |
| `AuditService` | Append-only audit records and queries |
| `ReportService` | SQL aggregations for operational reports |

FastAPI dependencies provide the database session (`get_db`) and the current
user (`get_current_user`, `require_roles`). Services are constructed per request
with the request-scoped session.

## Request flow: claim creation

`POST /api/v1/claims`

1. Route enforces role (`CUSTOMER` or `ADMIN`) and validates the body.
2. `ClaimService` resolves the customer. A customer can only use their own
   profile; an admin must pass `customer_id`.
3. The policy is loaded and validated: ownership, `ACTIVE` status, incident
   date inside `[start_date, expiry_date]`, and not in the future.
4. A unique reference is generated, the claim is flushed to obtain its id, and
   the initial status-history row (`null → SUBMITTED`) is added.
5. Duplicate detection narrows candidates in SQL and scores them in Python;
   the flag, score and check timestamp are persisted.
6. An audit record is appended and the whole unit `commit`s. Any failure rolls
   back claim, history, flag and audit together.

## Request flow: workflow transition

`POST /api/v1/claims/{id}/transition`

1. Route authenticates the user and validates `to_status`.
2. `WorkflowService` selects the claim `FOR UPDATE`, serializing concurrent
   transitions.
3. The state machine validates the edge, then role/assignment authorization is
   checked. A reviewer must be the assigned, active reviewer; a customer may
   only cancel their own `SUBMITTED` claim; admins may perform any allowed
   transition.
4. Required reasons and approval amounts are validated. Approval cannot exceed
   the claimed amount and defaults to it.
5. Claim status, status-history row and audit record are written and committed
   in one transaction.

## State machine

| From | Allowed to |
| --- | --- |
| `SUBMITTED` | `UNDER_REVIEW`, `CANCELLED` |
| `UNDER_REVIEW` | `APPROVED`, `REJECTED`, `ADDITIONAL_INFORMATION_REQUIRED`, `CANCELLED` |
| `ADDITIONAL_INFORMATION_REQUIRED` | `UNDER_REVIEW`, `CANCELLED` |
| `APPROVED` / `REJECTED` / `CANCELLED` | none (terminal) |

Implemented as a dictionary of frozensets in `app/services/state_machine.py`.
Invalid edges raise `InvalidTransitionError` (409) with the allowed targets in
the message. Empty target sets identify terminal states.

Additional business rules deliberately live in the service, not the state
machine: who may perform an edge, required reasons, approval amounts, and
customer cancellation restrictions depend on actor and data.

## Authentication and authorization

- Passwords are hashed with Argon2id (`argon2-cffi`), which is memory-hard and
  avoids bcrypt's 72-byte input limit.
- Access tokens are HS256 JWTs containing `sub`, `role`, `type="access"`, `iat`
  and `exp`. PyJWT validates signature, expiry and required claims.
- The role claim is informational; `get_current_user` reloads the user on every
  request so deactivation takes effect immediately.
- `require_roles(...)` produces dependencies for route-level role gates.
- Row-level scoping is enforced in services: a customer's list/get is always
  constrained to their customer id; a reviewer's list/get is constrained to
  their own reviewer id and active profile.
- Other customers' records return 403 after existence lookup. This is a
  deliberate trade-off: clearer client errors over hiding record existence.

## Transaction boundaries and concurrency

- Claim creation: claim + initial history + duplicate flag + audit.
- Transition: status update + history + audit under a row lock.
- Assignment: close previous interval + insert new assignment + claim assignee
  + audit under a row lock.
- Registration: user + customer + two audit records.
- Reviewer creation: user + reviewer + audit.

Partial unique index
`uq_claim_assignments_open_claim (claim_id) WHERE unassigned_at IS NULL`
prevents multiple open assignments even if application code regresses.

Automatic assignment reads workload without locking reviewers; two concurrent
assignments could pick the same least-loaded reviewer. This is documented as a
limitation; a stricter implementation would lock candidate rows or use a
database advisory lock.

## Duplicate detection

Candidates are limited in SQL to claims for the same customer or policy whose
incident date is within ±90 days, excluding cancelled claims, capped at 200.
Python then evaluates five rules and sums weights:

| Rule | Weight |
| --- | --- |
| Same policy | 40 |
| Same incident date | 30 |
| Similar claimed amount (±5%, minimum 10) | 15 |
| Same claim type | 10 |
| Same customer | 5 |

Scores are capped at 100. A candidate is reported when the score reaches 60.
The result includes the best score and each matching reference's triggered rule
names, keeping the decision explainable. Claims are flagged, never rejected.
See `docs/duplicate_detection.md`.

## Reviewer assignment

Explicit assignment verifies that the claim is not terminal, the reviewer
exists and both profile and user account are active. Automatic assignment uses:

```sql
SELECT reviewer, count(active claim)
FROM reviewers JOIN users ...
LEFT JOIN claims ON assigned_reviewer_id = reviewer.id
                AND status IN (SUBMITTED, UNDER_REVIEW, ADDITIONAL_INFORMATION_REQUIRED)
GROUP BY reviewer
ORDER BY count(active claims) ASC, reviewer.id ASC
LIMIT 1
```

The reviewer id is the deterministic tie-breaker. On reassignment, the current
reviewer is excluded from automatic selection so the operation actually moves
the claim.

## Audit trail

Every important mutation appends an `audit_logs` row containing actor, action,
entity type/id, old/new JSONB values (decimals/dates serialized), optional
reason and timestamp. Services add the audit row inside the same transaction as
the business change. There is no update/delete route; the only read endpoint is
admin-only and paginated.

## Reporting

Reports use SQL aggregation:

- `COUNT`, `SUM`, `COALESCE` for overview totals;
- aggregate `FILTER` for approved amount and pending count;
- `GROUP BY status/claim_type` with zero-filled Python maps for complete output;
- workload counts via `LEFT JOIN ... GROUP BY` so idle reviewers appear with 0;
- daily submissions via `date(submitted_at)` grouping.

Date filters are inclusive dates converted to half-open UTC datetime ranges,
keeping `submitted_at` indexed and avoiding per-row casting.

## Configuration and observability

- `pydantic-settings` reads environment variables over `.env`. One cached
  settings object is shared by the API and Alembic.
- Production startup refuses the development JWT secret.
- `RequestContextMiddleware` assigns/propagates a request id via `contextvars`,
  returns it in `X-Request-ID`, and logs one completion line per request.
- Logs are human-readable locally and JSON in production. Uvicorn's duplicate
  access log is suppressed in favor of the middleware line.
- `AppError` subclasses map to a stable error envelope. Unexpected exceptions
  are logged with tracebacks and returned as a generic 500.
- Request validation errors expose field paths/messages but never raw inputs
  (which can contain passwords).

## Health checks

- `/health` is liveness only and never touches the database.
- `/health/ready` runs `SELECT 1`; failure returns 503 with a safe body.

## Testing strategy

- Unit tests: configuration URL assembly, password/JWT behavior, state machine,
  duplicate amount tolerance. No database needed.
- Integration tests: PostgreSQL-backed HTTP tests for auth, RBAC, customers,
  policies, claims, edge cases, workflow, assignment, duplicates, reports and
  audit.
- Isolation: a dedicated `claimflow_test` database; schema rebuilt per session;
  each test wrapped in an outer transaction and rolled back. Sessions use
  SQLAlchemy's `join_transaction_mode="create_savepoint"` so service commits
  become savepoint releases, not permanent writes.
- The readiness test also covers the failure path with a broken session
  dependency.
- Migrations are verified separately with upgrade, downgrade and
  `alembic check`.

## Deliberate trade-offs

- **Synchronous SQLAlchemy:** simpler transaction reasoning and one driver for
  API, Alembic and tests. Async can be introduced inside the repository layer
  if concurrency demands it.
- **Heuristic duplicates, not ML:** deterministic, explainable and testable.
- **Denormalized current status/assignee:** fast list filters; history remains
  authoritative and is committed atomically.
- **403 for other users' resources:** clearer than 404 but reveals existence.
- **No generic base repository:** explicit queries are easier to read and
  optimize; the duplication is small.
- **No task queue:** claim processing is synchronous; notifications,
  auto-expiry and ML re-scoring are out of scope.

## Known architectural limitations

- No refresh-token rotation, revocation list, MFA or rate limiting.
- No policy expiry scheduler; policy status is explicit and coverage dates are
  enforced on submission.
- Offset pagination degrades on deep pages.
- Auto-assignment is not concurrency-safe across simultaneous admin requests.
- Single-database, single-tenant model.
