# ClaimFlow

A backend engine for managing the lifecycle of insurance claims, built with
FastAPI, PostgreSQL, SQLAlchemy 2.0 and Alembic.

ClaimFlow covers customer and policy records, claim submission and validation,
duplicate detection, reviewer assignment, a guarded approval workflow, an
immutable audit trail and SQL-backed operational reporting. It runs entirely
locally against synthetic data; it integrates with no real insurer or external
service.

> **Status:** All planned phases are implemented and verified locally. This is
> not a deployed production service, and no throughput benchmarks are claimed.

---

## Problem statement

Insurance claim processing requires more than CRUD. Claims must be validated
against policy coverage, moved through a controlled workflow by the right
people, protected against duplicate submissions, assigned fairly, and fully
traceable for audit. ClaimFlow models these concerns explicitly:

- a normalized relational schema with integrity constraints;
- a state machine instead of ad-hoc status writes;
- service-layer business rules and single-transaction multi-table writes;
- role-scoped access for admins, reviewers and customers;
- explainable duplicate detection and SQL-driven reporting.

## Features

### Authentication and authorization
- Customer self-registration with Argon2id password hashing.
- JWT access tokens (HS256), expiry validation and immediate account
  deactivation handling.
- Three roles: `ADMIN`, `REVIEWER`, `CUSTOMER`.
- Admin user management (list, activate/deactivate) and reviewer creation.
- Protected endpoints and role checks as dependencies; customers can only see
  their own records.

### Customers and policies
- Create, read, list and update customers with admin-only mutations.
- Paginated policy records with type, coverage, validity dates and status.
- Validation: coverage > 0, expiry after start, unique policy number, existing
  customer, role-scoped visibility.

### Claims
- Customer claim submission (admins may submit on behalf of a customer).
- Validation: positive amount, policy ownership, active policy, incident date
  inside the coverage window and not in the future, required fields.
- Reference generation, status, assignment and duplicate-flag fields.
- Filtering by status, type, policy, customer, incident dates and submission
  dates; allow-listed sorting and bounded pagination.
- Customers may edit only their own claim and only before review starts;
  status and other sensitive fields are not part of the update schema.

### Workflow
```
SUBMITTED ──► UNDER_REVIEW ──► APPROVED
    │              ├────────► REJECTED
    │              ├────────► ADDITIONAL_INFORMATION_REQUIRED ──► UNDER_REVIEW
    └──────────────┴────────► CANCELLED
```
- Every transition is validated by a dedicated state machine.
- Only the assigned reviewer, an admin, or (for cancellation only) the owning
  customer may act.
- Reasons are mandatory for rejection, cancellation and information requests.
- Approved amount defaults to the claimed amount and cannot exceed it.
- Transition, status history and audit record are committed atomically under a
  row lock.

### Duplicate detection
- Deterministic, rule-based scoring across policy, customer, incident date,
  claim type and amount similarity.
- Candidates are narrowed in SQL, then scored in Python with sets/maps.
- Returns matching references, triggered rules and a 0–100 risk score.
- Flags claims for reviewer attention; never rejects automatically.
- See [`docs/duplicate_detection.md`](docs/duplicate_detection.md).

### Reviewer assignment
- Explicit assignment/reassignment by admins, with assignment history.
- Automatic assignment selects the active reviewer with the fewest active
  claims; ties break on reviewer id (deterministic).
- Workload aggregation is done in SQL.
- Inactive reviewers cannot be assigned or access claims.

### Audit trail
- Append-only audit records for registration, users, customers, policies,
  reviewer creation/updates, claim creation/updates, assignments and status
  changes.
- Actor, action, entity type/id, old/new values, reason and timestamp.
- Read-only admin endpoint; no update or delete routes exist.

### Reporting
- Overview totals (claims, claimed amount, approved amount, pending).
- Claims grouped by status and by type.
- Reviewer workload.
- Daily submissions over a date range.
- SQL `GROUP BY`/`FILTER` aggregation; no full-table loads into Python.

---

## Technology stack

| Concern | Choice |
| --- | --- |
| Language | Python 3.12 |
| API | FastAPI + Uvicorn |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy 2.0 (synchronous, `psycopg` 3) |
| Migrations | Alembic |
| Validation | Pydantic v2 / pydantic-settings |
| Auth | PyJWT + Argon2id (`argon2-cffi`) |
| Tests | Pytest + HTTPX / FastAPI TestClient |
| Runtime | Docker + Docker Compose |

Direct dependencies are pinned in [`requirements.txt`](requirements.txt);
test-only packages are in [`requirements-dev.txt`](requirements-dev.txt).

## Architecture

```
HTTP request
    │
    ▼
API routes (app/api/routes)        validation, auth dependencies, status codes
    │
    ▼
Services (app/services)            business rules, state machine, transactions
    │
    ▼
Repositories (app/repositories)    SQLAlchemy queries, no commits
    │
    ▼
PostgreSQL
```

```
app/
├── main.py                 app factory, middleware, error handlers, lifespan
├── core/                   config, security, dependencies, logging, exceptions
├── api/
│   ├── router.py           /api/v1 route registration
│   └── routes/             auth, users, customers, policies, claims,
│                           reviewers, reports, audit, health
├── models/                 SQLAlchemy models and enums
├── schemas/                Pydantic request/response contracts
├── repositories/           query/persistence layer
├── services/               claim, workflow, assignment, duplicate, audit,
│                           customer, policy, reviewer, report, auth
├── db/                     declarative base, engine and session dependency
└── utils/                  time and date helpers
alembic/                    migration environment and revisions
tests/                      unit + PostgreSQL integration tests
scripts/seed_data.py        synthetic demo data
docs/                       architecture, database design, examples
```

Design notes:

- Routes never commit transactions; services own transaction boundaries.
- Repositories return ORM entities and never commit.
- ORM models are never serialized directly; response schemas prevent leaking
  password hashes or internal fields.
- A shared settings object feeds both the API and Alembic, so credentials exist
  only in the environment/`.env`.
- Synchronous SQLAlchemy keeps transaction semantics simple and shares one
  driver with migrations and tests.

See [`docs/architecture.md`](docs/architecture.md) for request flows, the state
machine, concurrency handling, DSA reasoning and deliberate trade-offs.

## Database design

Eight tables: `users`, `customers`, `policies`, `claims`, `reviewers`,
`claim_assignments`, `claim_status_history`, `audit_logs`.

Highlights:

- Surrogate `BIGINT` identity primary keys; unique business identifiers
  (`email`, `policy_number`, `claim_reference`).
- `customers.user_id` is nullable and unique: a customer can exist without a
  portal login, but each login maps to at most one customer.
- Claims reference both customer and policy; policy ownership is validated in
  the service layer because it spans two foreign keys.
- `NUMERIC(14,2)` for money, `TIMESTAMPTZ` in UTC for time.
- `claim_assignments.unassigned_at IS NULL` identifies the open assignment; a
  partial unique index enforces one open assignment per claim.
- Current claim status and assignee are denormalized on `claims` for filtering;
  history tables remain authoritative and are written in the same transaction.
- Audit rows use a soft polymorphic `(entity_type, entity_id)` reference so they
  survive entity changes.
- FKs use `RESTRICT` for customer/policy claim references, `SET NULL` for
  optional actors, and `CASCADE` only for claim-owned history rows.

Full DDL rationale, indexes and `EXPLAIN` observations:
[`docs/database_design.md`](docs/database_design.md).

## API overview

Base path: `/api/v1`. Interactive docs: `/docs`.

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | public | Liveness |
| GET | `/health/ready` | public | Readiness incl. `SELECT 1` |
| POST | `/auth/register` | public | Register a customer account |
| POST | `/auth/login` | public | Obtain a JWT |
| GET | `/auth/me` | authenticated | Current profile |
| GET | `/users` | admin | List users |
| PATCH | `/users/{id}/status` | admin | Activate/deactivate |
| POST | `/customers` | admin | Create customer |
| GET | `/customers` | authenticated, scoped | List customers |
| GET | `/customers/{id}` | owner/staff | Get customer |
| PATCH | `/customers/{id}` | admin | Update customer |
| POST | `/policies` | admin | Create policy |
| GET | `/policies` | authenticated, scoped | List/filter policies |
| GET | `/policies/{id}` | owner/staff | Get policy |
| PATCH | `/policies/{id}` | admin | Update policy |
| POST | `/claims` | customer/admin | Create and submit a claim |
| GET | `/claims` | authenticated, scoped | Filter/sort/paginate claims |
| GET | `/claims/{id}` | owner/staff | Get claim |
| PATCH | `/claims/{id}` | owner (pre-review) / admin | Update details |
| POST | `/claims/{id}/assign` | admin | Assign/reassign; auto if omitted |
| POST | `/claims/{id}/transition` | admin/assigned reviewer/customer cancel | Workflow transition |
| GET | `/claims/{id}/history` | owner/staff | Status history |
| GET | `/claims/{id}/duplicates` | owner/staff | Explainable duplicate check |
| GET | `/claims/{id}/assignments` | admin | Assignment history |
| POST | `/reviewers` | admin | Create reviewer account |
| GET | `/reviewers` | admin/reviewer | List reviewers |
| GET | `/reviewers/{id}` | admin/reviewer | Get reviewer |
| PATCH | `/reviewers/{id}` | admin | Update reviewer |
| GET | `/reviewers/{id}/claims` | admin/self | Assigned claims |
| GET | `/reports/overview` | admin/reviewer | Totals and pending count |
| GET | `/reports/claims-by-status` | admin/reviewer | Status aggregation |
| GET | `/reports/claims-by-type` | admin/reviewer | Type aggregation |
| GET | `/reports/reviewer-workload` | admin/reviewer | Active load per reviewer |
| GET | `/reports/submissions` | admin/reviewer | Daily submissions |
| GET | `/audit-logs` | admin | Read-only audit records |

**Endpoint adjustment:** claim creation and submission are a single operation.
`POST /claims` validates and creates the claim in `SUBMITTED`; there is no
separate `/claims/{id}/submit` endpoint. Adding a draft state would have
introduced a status outside the specified lifecycle without a requirement for
drafts.

Responses use a consistent error envelope:

```json
{"error": {"code": "not_found", "message": "Claim not found.", "request_id": "..."}}
```

## Quick start (local)

### Prerequisites
- Python 3.12+
- Docker (for PostgreSQL)
- `pip` or [`uv`](https://github.com/astral-sh/uv)

### 1. Configure and start PostgreSQL

```bash
cp .env.example .env
docker compose up -d db
```

PostgreSQL is published on host port **5433** by default to avoid conflicts
with a local server on 5432. Adjust `POSTGRES_HOST_PORT` and `POSTGRES_PORT`
together if needed.

### 2. Create a virtual environment and install

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
# or: uv venv --python 3.12 && uv pip install -r requirements-dev.txt
```

### 3. Migrate and seed

```bash
alembic upgrade head
python -m scripts.seed_data
```

### 4. Run

```bash
uvicorn app.main:app --reload
```

- API docs: <http://localhost:8000/docs>
- Health: <http://localhost:8000/health>
- Readiness: <http://localhost:8000/health/ready>

### Demo accounts

All seeded accounts share the password from `SEED_PASSWORD`
(`DemoPass123!` by default).

| Role | Email |
| --- | --- |
| Admin | `admin@claimflow.dev` |
| Reviewer | `riley.reviewer@claimflow.dev` |
| Reviewer | `jordan.reviewer@claimflow.dev` |
| Customer | `aarav@claimflow.dev` |
| Customer | `diya@claimflow.dev` |
| Customer | `rohan@claimflow.dev` |

The seed creates 3 customers, 6 policies and 10 claims across every status,
including one flagged duplicate pair. It is idempotent and refuses to run when
users already exist.

## Web console

`web/` is a React + TypeScript + Tailwind console for the API: one-click demo
sign-in per role, a dashboard built on the reporting endpoints, filterable and
paginated claim lists, claim detail with the status timeline, duplicate check,
reviewer assignment and only the workflow transitions the state machine allows,
a claim submission form with coverage-window hints, and the admin audit trail.

```bash
uvicorn app.main:app --reload          # API on :8000
cd web && npm install && npm run dev   # console on :5173, proxies /api to :8000
```

## Hosted demo (Vercel + Neon)

The repository deploys to Vercel as one project: `web/` is built as static
files and the API runs as a Python function (`api/index.py`) behind `/api/*`,
`/health`, `/docs` and `/redoc`. PostgreSQL is a Neon database attached through
the Vercel integration, which sets `DATABASE_URL`; `postgres://` URLs are
converted to the psycopg driver automatically, and serverless instances use one
connection per request (`NullPool`).

On a cold start the function applies Alembic migrations and seeds the demo data
when the database is empty, under a PostgreSQL advisory lock. A daily Vercel Cron
job calls `/internal/demo/reset` (authorised with `CRON_SECRET`) to restore the
synthetic dataset. Required environment variables: `DATABASE_URL`,
`JWT_SECRET_KEY`, `ENVIRONMENT=production`, `CRON_SECRET`.

## Running with Docker Compose

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec api python -m scripts.seed_data
```

The API container waits for PostgreSQL to become healthy, applies
`alembic upgrade head`, then starts Uvicorn. Data persists in the
`postgres_data` volume. Change `API_HOST_PORT` if port 8000 is occupied.

```bash
docker compose logs -f api
docker compose down          # keep data
docker compose down -v       # also delete the database volume
```

## Configuration

Settings come from environment variables, with `.env` used for local
development. `.env` is git-ignored; only `.env.example` is committed.

| Variable | Default | Purpose |
| --- | --- | --- |
| `ENVIRONMENT` | `local` | `local`, `test`, `staging`, `production` |
| `DEBUG` | `false` | SQL echo and development behavior |
| `API_V1_PREFIX` | `/api/v1` | API prefix |
| `LOG_LEVEL` | `INFO` | Logging threshold |
| `POSTGRES_HOST` | `localhost` | Database host |
| `POSTGRES_PORT` | `5432` | Database port (compose example uses 5433) |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `claimflow` | Credentials |
| `DATABASE_URL` | unset | Full SQLAlchemy URL; overrides parts |
| `JWT_SECRET_KEY` | dev placeholder | HMAC signing key |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Token lifetime |
| `POSTGRES_HOST_PORT` | `5433` | Host port published by compose |
| `API_HOST_PORT` | `8000` | Host port published by compose |
| `SEED_PASSWORD` | `DemoPass123!` | Shared password for seed accounts |
| `TEST_POSTGRES_DB` | `claimflow_test` | Database used by tests |
| `TEST_DATABASE_URL` | unset | Full URL for an isolated test database (name must end `_test`) |

Production refuses to start with the development JWT secret. Use a random
value of at least 32 bytes, e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

## Migrations

```bash
alembic upgrade head
alembic current
alembic revision --autogenerate -m "describe change"
alembic downgrade -1
alembic check          # verify models and schema agree
```

Revision `0001` is an empty baseline that establishes Alembic's version table.
Revision `0002` creates the domain schema. Both upgrade and downgrade paths were
executed successfully during development, and `alembic check` reports no
pending operations.

## Tests

Ensure PostgreSQL is running (the compose `db` service is enough).

```bash
pytest
pytest -m "not integration"   # fast unit tests, no database
ruff check app tests scripts  # lint
```

- 117 tests: state machine, password/JWT security, configuration, duplicate
  scoring, and integration coverage of auth, roles, customers, policies,
  claims, validation edge cases, workflow, assignment, duplicates, audit and
  reports.
- Tests use a separate database (`claimflow_test`), create it automatically, and
  rebuild its schema per session. Each test runs inside an outer transaction
  that is rolled back, so development data is untouched.
- Test schema is created with SQLAlchemy metadata for speed; the Alembic
  migrations are verified separately with `alembic upgrade/downgrade` and
  `alembic check`.

## Data structures and algorithms

This project uses structures where they solve a real problem, not for
decoration:

| Technique | Where | Why / complexity |
| --- | --- | --- |
| Dictionary state machine | `services/state_machine.py` | O(1) transition lookup; single source of truth |
| Set of active statuses / triggered rules | duplicate detection, workload | O(1) membership, no duplicate signals |
| Dict rule weights | duplicate detection | Named, tunable scoring |
| SQL candidate narrowing + Python scoring | duplicates | Avoid loading all claims; O(c·k), c ≤ 200 candidates, k = 5 rules |
| SQL `ORDER BY` + `LIMIT/OFFSET` | claim lists | Database sorts in indexed order; no Python full scans |
| SQL `GROUP BY` + aggregate `FILTER` | reports/workload | Aggregation close to data, O(n) scan/O(r log r) sort over grouped rows |
| Partial unique index | open assignment | Database-enforced one current reviewer per claim |
| Composite indexes | claims, audit, assignments | Match real filter/order shapes |

Trade-offs: a hash-map cache of duplicate signatures could speed repeated scans
but adds invalidation complexity; current SQL narrowing is easier to keep
correct. Offset pagination is simple and adequate for this scale but degrades
on deep pages; keyset pagination is listed as future work. In-memory filtering
of all claims was deliberately rejected in favor of SQL predicates.

Actual `EXPLAIN (ANALYZE)` on the seeded database confirms index scans for the
claim queue and audit timelines; details are in the database design document.

## Security and reliability

- Argon2id password hashing; hashes never leave the database.
- JWT signature, expiry and token-type validation; role is re-read from the
  database, so deactivated accounts lose access immediately.
- Role-scoped queries enforced in services, not only in routes.
- Request bodies are strict (`extra="forbid"`): customers cannot submit
  `status`, `role`, or other hidden fields.
- Validation errors omit raw input values, preventing password echo.
- ORM/parameterized SQL only; sort fields come from a literal allow-list.
- Generic 500 responses; full exceptions stay in server logs. Request IDs
  correlate responses and logs.
- Multi-table writes use a single transaction and row locks for transitions and
  assignment.
- Readiness isolates database failures and returns 503 without driver details.
- Structured JSON logs in production; readable logs locally.
- No secrets are committed; Docker uses environment variables.

## Known limitations

- Local-only demo; no production deployment, real insurer integration,
  notifications, or benchmark claims.
- Duplicate detection is heuristic and limited to a 90-day incident window;
  it does not compare free-text descriptions or use ML.
- Automatic assignment is least-active-load only; it does not model reviewer
  skills, claim complexity, or concurrent assignment races beyond the claim row
  lock.
- Policy expiry is not advanced by a scheduled job; status is explicit and
  coverage dates are still enforced on submission.
- JWT access tokens only: no refresh tokens, revocation list, MFA, password
  reset, or rate limiting.
- Offset pagination, no keyset/cursor API.
- Audit logs are exposed only as a read-only admin list; no export pipeline.
- Repository tests use `create_all` for the test schema rather than replaying
  Alembic per session (migrations are verified separately).
- Admin accounts are bootstrapped by the seed script; the API exposes reviewer
  creation and user activation, but not a generic "create admin" endpoint.
- An admin-created customer without a portal login must be linked by an
  administrator outside the current API surface; public registration refuses
  an email already used by an unlinked customer to avoid account takeover.

## Future improvements

- Keyset pagination for claim queues and audit logs.
- Background job to expire policies and re-check pending claims.
- Duplicate review queue with reviewer dispositions and ML-assisted text
  similarity behind the same explainable interface.
- Reviewer skills/capacity and optimistic locking for auto-assignment.
- Refresh tokens, token revocation, MFA, rate limiting and audit export.
- Prometheus metrics, tracing and CI pipeline with migration checks.
- Contract tests generated from OpenAPI and load tests with measured results.

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — layering, flows, state
  machine, DSA reasoning, concurrency, testing.
- [`docs/database_design.md`](docs/database_design.md) — tables, constraints,
  indexes, normalization, `EXPLAIN` results.
- [`docs/duplicate_detection.md`](docs/duplicate_detection.md) — rules, weights,
  complexity, limitations.
- [`docs/api_examples.md`](docs/api_examples.md) — runnable curl walkthrough.
