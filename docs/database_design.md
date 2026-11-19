# ClaimFlow Database Design

PostgreSQL 16, SQLAlchemy 2.0 declarative models, Alembic-only schema changes.
This document describes the implemented schema after revision `0002`.

## Entity relationship overview

```
users 1 ──── 0..1 customers          (customers.user_id, nullable unique)
users 1 ──── 0..1 reviewers          (reviewers.user_id, required unique)
customers 1 ──── * policies
customers 1 ──── * claims
policies  1 ──── * claims
reviewers 1 ──── * claims            (claims.assigned_reviewer_id, current only)
claims    1 ──── * claim_assignments * ──── 1 reviewers
claims    1 ──── * claim_status_history
users     1 ──── * audit_logs        (actor_id, nullable)
```

`audit_logs.entity_type/entity_id` is a soft reference, intentionally not a
foreign key, so audit history is not removed or blocked by business entities.

## Tables

### `users`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `BIGINT` identity | PK |
| `email` | `VARCHAR(320)` | unique, normalized to lowercase by services |
| `full_name` | `VARCHAR(200)` | required |
| `password_hash` | `VARCHAR(255)` | Argon2id hash; never exposed |
| `role` | `VARCHAR(40)` + CHECK | `ADMIN`, `REVIEWER`, `CUSTOMER` |
| `is_active` | `BOOLEAN` | default true |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | UTC server defaults |

### `customers`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `BIGINT` identity | PK |
| `user_id` | `BIGINT` FK → `users.id` | nullable, unique, `ON DELETE SET NULL` |
| `full_name` | `VARCHAR(200)` | required |
| `email` | `VARCHAR(320)` | unique |
| `phone` | `VARCHAR(32)` | nullable |
| timestamps | `TIMESTAMPTZ` | |

A customer may exist without a login (admin-entered insured party). A login maps
to at most one customer. Customers without a linked user cannot submit through
the API; admins can submit on their behalf.

### `policies`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `BIGINT` identity | PK |
| `customer_id` | FK → `customers.id` | `ON DELETE RESTRICT` |
| `policy_number` | `VARCHAR(64)` | unique |
| `policy_type` | `VARCHAR(40)` + CHECK | AUTO, HEALTH, HOME, LIFE, TRAVEL, OTHER |
| `coverage_amount` | `NUMERIC(14,2)` | CHECK > 0 |
| `start_date`, `expiry_date` | `DATE` | CHECK expiry > start |
| `status` | `VARCHAR(40)` + CHECK | ACTIVE, EXPIRED, CANCELLED |
| timestamps | `TIMESTAMPTZ` | |

### `reviewers`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `BIGINT` identity | PK |
| `user_id` | FK → `users.id` | required, unique, `ON DELETE CASCADE` |
| `specialization` | `VARCHAR(100)` | nullable |
| `is_active` | `BOOLEAN` | default true; inactive reviewers cannot receive/process claims |
| timestamps | `TIMESTAMPTZ` | |

### `claims`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `BIGINT` identity | PK |
| `customer_id` | FK → `customers.id` | `ON DELETE RESTRICT` |
| `policy_id` | FK → `policies.id` | `ON DELETE RESTRICT` |
| `claim_reference` | `VARCHAR(40)` | unique, generated `CLM-YYYYMMDD-XXXXXXXX` |
| `claim_type` | `VARCHAR(40)` + CHECK | same domain as policy type |
| `description` | `TEXT` | required, minimum enforced in schema (10 chars) |
| `claimed_amount` | `NUMERIC(14,2)` | CHECK > 0 |
| `incident_date` | `DATE` | coverage/future validation in service |
| `submitted_at` | `TIMESTAMPTZ` | submission timestamp |
| `status` | `VARCHAR(40)` + CHECK | six-state lifecycle |
| `assigned_reviewer_id` | FK → `reviewers.id` | nullable, `ON DELETE SET NULL` |
| `approved_amount` | `NUMERIC(14,2)` | nullable, CHECK ≥ 0; set on approval |
| `duplicate_flag` | `BOOLEAN` | default false |
| `duplicate_risk_score` | `INTEGER` | nullable, CHECK 0–100 |
| `duplicate_checked_at` | `TIMESTAMPTZ` | nullable |
| `created_at`, `updated_at` | `TIMESTAMPTZ` | |

Policy/customer consistency spans two foreign keys. It is enforced in
`ClaimService` rather than by a composite FK. A composite FK would require a
redundant unique key on `(policies.id, policies.customer_id)` and complicate the
relationship mapping; the service check is covered by tests. The trade-off is
that direct SQL inserts bypassing the application could create an inconsistent
claim.

### `claim_assignments`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `BIGINT` identity | PK |
| `claim_id` | FK → `claims.id` | `ON DELETE CASCADE` |
| `reviewer_id` | FK → `reviewers.id` | `ON DELETE RESTRICT` |
| `assigned_by_id` | FK → `users.id` | nullable, `ON DELETE SET NULL` |
| `assigned_at` | `TIMESTAMPTZ` | |
| `unassigned_at` | `TIMESTAMPTZ` | nullable; `NULL` = open assignment |
| `reason` | `TEXT` | optional assignment/unassignment note |

Historical intervals preserve who held a claim and when. Reassignment closes
the old row and inserts a new one.

### `claim_status_history`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `BIGINT` identity | PK |
| `claim_id` | FK → `claims.id` | `ON DELETE CASCADE` |
| `from_status` | `VARCHAR(40)` | nullable for initial submission |
| `to_status` | `VARCHAR(40)` | required |
| `changed_by_id` | FK → `users.id` | nullable, `ON DELETE SET NULL` |
| `changed_at` | `TIMESTAMPTZ` | |
| `reason` | `TEXT` | required by service for reject/cancel/info request |

### `audit_logs`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `BIGINT` identity | PK |
| `actor_id` | FK → `users.id` | nullable, `ON DELETE SET NULL` |
| `action` | `VARCHAR(64)` | e.g. `CLAIM_APPROVED` |
| `entity_type` | `VARCHAR(32)` | CLAIM/CUSTOMER/POLICY/REVIEWER/USER |
| `entity_id` | `BIGINT` | soft reference |
| `old_values`, `new_values` | `JSONB` | serialized decimals/dates/enums |
| `reason` | `TEXT` | optional |
| `created_at` | `TIMESTAMPTZ` | append-only |

## Normalization decisions

- Customer, policy, claim, reviewer and user data are separated into entities
  with foreign keys; no repeated customer/policy text in claims.
- Assignment history is its own table rather than repeated columns on claims.
- Status history stores each transition; the current status on `claims` is a
  deliberate denormalization for indexed filtering. It is updated in the same
  transaction as the history row.
- `claims.assigned_reviewer_id` is likewise a current-state projection of the
  open assignment. Both are kept because list queries and permissions need fast
  access without joining history.
- Money uses exact `NUMERIC`, not floating point. All timestamps are timezone-
  aware and stored in UTC.

## Referential actions

| Relationship | Action | Reason |
| --- | --- | --- |
| customer → user | `SET NULL` | deleting a login should not delete the customer record |
| reviewer → user | `CASCADE` | a reviewer profile is meaningless without its login |
| policy → customer | `RESTRICT` | policies must not silently disappear |
| claim → customer/policy | `RESTRICT` | preserve financial records |
| assignment/history → claim | `CASCADE` | claim-owned child records |
| assignment reviewer | `RESTRICT` | history must reference a real reviewer |
| audit actor | `SET NULL` | audit record survives actor removal |

No delete endpoints are exposed in the API; these rules protect integrity for
future administrative operations.

## Indexes

| Index | Shape | Serves |
| --- | --- | --- |
| `uq_users_email`, `uq_customers_email` | unique | login/lookup and duplicate prevention |
| `uq_policies_policy_number` | unique | policy lookup |
| `uq_claims_claim_reference` | unique | public claim reference |
| `ix_policies_customer_id`, `ix_policies_status` | single | policy filters |
| `ix_claims_status` | single | status filters |
| `ix_claims_customer_id`, `ix_claims_policy_id` | single | scoping/duplicate candidates |
| `ix_claims_incident_date` | single | date filters/duplicate windows |
| `ix_claims_assigned_reviewer_id` | single | reviewer queues |
| `ix_claims_claim_type` | single | type reporting/filters |
| `ix_claims_status_created_at` | composite | queue filter + newest-first sort |
| `uq_claim_assignments_open_claim` | partial unique on `claim_id WHERE unassigned_at IS NULL` | one current assignment |
| `ix_claim_assignments_reviewer_open` | `(reviewer_id, unassigned_at)` | workload/history |
| `ix_claim_status_history_claim_changed` | `(claim_id, changed_at)` | claim timeline |
| `ix_audit_logs_entity` | `(entity_type, entity_id, created_at)` | entity audit timeline |
| `ix_audit_logs_actor` | `(actor_id, created_at)` | actor activity |
| `ix_audit_logs_action` | `(action, created_at)` | action filtering |

Indexes were chosen from actual query shapes (filters, sort keys, joins), not
added speculatively. Unused single-column indexes can be dropped if they do not
help the planner in production.

## Query plan observations

With the 10-claim seed data, PostgreSQL chose the intended indexes:

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT id FROM claims
WHERE status = 'UNDER_REVIEW'
ORDER BY created_at DESC LIMIT 20;
```

```
Limit (actual time=0.013..0.014 rows=2)
  -> Index Scan Backward using ix_claims_status_created_at on claims
       Index Cond: ((status)::text = 'UNDER_REVIEW'::text)
```

```sql
EXPLAIN (ANALYZE)
SELECT id FROM audit_logs
WHERE entity_type = 'CLAIM' AND entity_id = 2
ORDER BY created_at DESC LIMIT 20;
```

```
Limit (actual time=0.038..0.039 rows=3)
  -> Index Scan Backward using ix_audit_logs_entity on audit_logs
       Index Cond: (entity_type = 'CLAIM' AND entity_id = 2)
```

These are correctness/usage checks on a tiny dataset, not performance
benchmarks. Plans will change with data volume and distribution.

## Transaction boundaries

| Operation | Writes committed together |
| --- | --- |
| Registration | user, customer, audit records |
| Claim creation | claim, initial status history, duplicate fields, audit |
| Transition | claim status/approved amount, history, audit |
| Assignment | claim assignee, old interval close, new interval, audit |
| Reviewer creation | user, reviewer profile, audit |
| Customer/policy update | entity update, audit |

Workflow and assignment lock the claim row (`SELECT ... FOR UPDATE`) before
mutation to serialize concurrent operations.

## Migrations

- `alembic upgrade head` is the only supported schema creation path for the
  application.
- `0001` is an empty baseline that initializes `alembic_version`.
- `0002` creates all domain tables, checks, indexes and the partial unique
  index.
- `alembic downgrade base` and a subsequent upgrade were exercised successfully.
- `alembic check` reports no difference between models and the migrated schema.

Tests use SQLAlchemy `create_all` against a disposable `claimflow_test`
database for speed; migration correctness is verified separately rather than
being conflated with test setup.

## Data integrity not delegated to the database

- Policy ownership of a claim (service validation).
- Incident date inside coverage and not in the future (service validation).
- Reviewer role/assignment authorization (service/dependency).
- Legal workflow transitions (state machine).
- At least one active administrator (service check).

These depend on request context or cross-row business rules and are covered by
integration tests.
