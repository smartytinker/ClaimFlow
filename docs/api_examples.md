# ClaimFlow API Examples

A runnable walkthrough against the local seeded database. Start the API and
seed the demo data first (see the README).

```bash
export API=http://localhost:8000
export ADMIN_TOKEN=$(curl -s -X POST "$API/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@claimflow.dev","password":"DemoPass123!"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
```

All protected requests use `Authorization: Bearer <token>`.

## Authentication

### Register a customer

```bash
curl -s -X POST "$API/api/v1/auth/register" \
  -H 'Content-Type: application/json' \
  -d '{
    "full_name": "New Customer",
    "email": "new.customer@claimflow.dev",
    "password": "StrongPass123!",
    "phone": "555-0109"
  }'
```

```json
{
  "id": 10,
  "email": "new.customer@claimflow.dev",
  "full_name": "New Customer",
  "role": "CUSTOMER",
  "is_active": true,
  "created_at": "2026-11-20T02:30:00Z"
}
```

Passwords and hashes are never returned.

### Login

```bash
curl -s -X POST "$API/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d '{"email":"aarav@claimflow.dev","password":"DemoPass123!"}'
```

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 3600
}
```

```bash
export CUSTOMER_TOKEN=$(curl -s -X POST "$API/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d '{"email":"aarav@claimflow.dev","password":"DemoPass123!"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
```

### Current profile

```bash
curl -s "$API/api/v1/auth/me" -H "Authorization: Bearer $CUSTOMER_TOKEN"
```

## Customers and policies

### Admin creates a customer

```bash
curl -s -X POST "$API/api/v1/customers" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"full_name":"Alex Example","email":"alex@claimflow.dev","phone":"555-0123"}'
```

### List policies (customer scope)

The seeded customer owns policies 1 and 2. A customer token only ever returns
their own policies, regardless of query parameters.

```bash
curl -s "$API/api/v1/policies?limit=1" \
  -H "Authorization: Bearer $CUSTOMER_TOKEN"
```

```json
{
  "items": [
    {
      "id": 1,
      "customer_id": 1,
      "policy_number": "POL-AUTO-1001",
      "policy_type": "AUTO",
      "coverage_amount": "250000.00",
      "start_date": "2026-05-24",
      "expiry_date": "2027-11-20",
      "status": "ACTIVE",
      "created_at": "2026-11-19T20:55:52Z",
      "updated_at": "2026-11-19T20:55:52Z"
    }
  ],
  "total": 2,
  "limit": 1,
  "offset": 0
}
```

Actual dates depend on when you ran the seed.

### Admin creates a policy

```bash
curl -s -X POST "$API/api/v1/policies" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{
    "customer_id": 1,
    "policy_number": "POL-NEW-9001",
    "policy_type": "TRAVEL",
    "coverage_amount": "75000.00",
    "start_date": "2026-01-01",
    "expiry_date": "2027-01-01",
    "status": "ACTIVE"
  }'
```

Validation errors return 422 with a stable envelope and no raw input echo:

```json
{
  "error": {
    "code": "request_validation_error",
    "message": "Request validation failed.",
    "details": [
      {"field": "body.expiry_date", "message": "...", "type": "value_error"}
    ],
    "request_id": "..."
  }
}
```

## Claims

### Customer submits a claim

Use an incident date inside the policy coverage window and not in the future:

```bash
INCIDENT_DATE=$(python3 -c 'from datetime import date,timedelta; print((date.today()-timedelta(days=3)).isoformat())')

curl -s -X POST "$API/api/v1/claims" \
  -H "Authorization: Bearer $CUSTOMER_TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{
    \"policy_id\": 1,
    \"claim_type\": \"AUTO\",
    \"description\": \"Rear bumper damage in a parking-lot collision.\",
    \"claimed_amount\": \"1250.00\",
    \"incident_date\": \"$INCIDENT_DATE\"
  }"
```

```json
{
  "id": 11,
  "customer_id": 1,
  "policy_id": 1,
  "claim_reference": "CLM-20261120-1A2B3C4D",
  "claim_type": "AUTO",
  "description": "Rear bumper damage in a parking-lot collision.",
  "claimed_amount": "1250.00",
  "incident_date": "2026-11-17",
  "submitted_at": "2026-11-20T02:31:00Z",
  "status": "SUBMITTED",
  "assigned_reviewer_id": null,
  "approved_amount": null,
  "duplicate_flag": false,
  "duplicate_risk_score": 0,
  "duplicate_checked_at": "2026-11-20T02:31:00Z",
  "created_at": "2026-11-20T02:31:00Z",
  "updated_at": "2026-11-20T02:31:00Z"
}
```

`POST /claims` creates and submits in one step. There is no separate `/submit`
endpoint.

### List and filter claims

```bash
curl -s "$API/api/v1/claims?status=UNDER_REVIEW&claim_type=AUTO&limit=10&sort_by=claimed_amount&sort_order=desc" \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```

Supported filters: `status`, `claim_type`, `customer_id`, `policy_id`,
`reviewer_id`, `incident_from`, `incident_to`, `submitted_from`,
`submitted_to`. Sorting fields are allow-listed.

### Update a submitted claim (customer)

```bash
curl -s -X PATCH "$API/api/v1/claims/11" \
  -H "Authorization: Bearer $CUSTOMER_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"description":"Updated description with the repair estimate attached."}'
```

Attempting to include `status` returns 422 because request schemas forbid
unknown fields and status is not customer-editable.

### Duplicate check

Seed claims 4 and 5 are an intentional duplicate pair:

```bash
export DIYA_TOKEN=$(curl -s -X POST "$API/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d '{"email":"diya@claimflow.dev","password":"DemoPass123!"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

curl -s "$API/api/v1/claims/5/duplicates" \
  -H "Authorization: Bearer $DIYA_TOKEN"
```

```json
{
  "claim_id": 5,
  "possible_duplicate": true,
  "risk_score": 100,
  "matches": [
    {
      "claim_id": 4,
      "claim_reference": "CLM-SEED-0004",
      "risk_score": 100,
      "matched_rules": [
        "same_policy",
        "same_incident_date",
        "similar_claimed_amount",
        "same_claim_type",
        "same_customer"
      ],
      "status": "SUBMITTED",
      "incident_date": "2026-11-12",
      "claimed_amount": "3200.00"
    }
  ],
  "checked_at": "2026-11-20T02:32:00Z"
}
```

## Assignment and workflow

### Assign

Explicit assignment picks reviewer 1. Omit `reviewer_id` to let the service
choose the least-loaded active reviewer, with reviewer id as the deterministic
tie-breaker.

```bash
curl -s -X POST "$API/api/v1/claims/11/assign" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"reviewer_id": 1, "reason": "Auto-route by specialization"}'
```

### Reviewer moves the claim to review and approves it

```bash
export REVIEWER_TOKEN=$(curl -s -X POST "$API/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d '{"email":"riley.reviewer@claimflow.dev","password":"DemoPass123!"}' \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')

curl -s -X POST "$API/api/v1/claims/11/transition" \
  -H "Authorization: Bearer $REVIEWER_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"to_status":"UNDER_REVIEW"}'

curl -s -X POST "$API/api/v1/claims/11/transition" \
  -H "Authorization: Bearer $REVIEWER_TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"to_status":"APPROVED","approved_amount":"1100.00"}'
```

If `approved_amount` is omitted it defaults to the claimed amount. It cannot
exceed the claim.

Invalid transitions return:

```http
HTTP/1.1 409 Conflict
```

```json
{
  "error": {
    "code": "invalid_transition",
    "message": "Cannot transition from SUBMITTED to APPROVED. Allowed targets: CANCELLED, UNDER_REVIEW.",
    "request_id": "..."
  }
}
```

### Status history

```bash
curl -s "$API/api/v1/claims/11/history" \
  -H "Authorization: Bearer $CUSTOMER_TOKEN"
```

```json
[
  {"id": 11, "from_status": null, "to_status": "SUBMITTED", "changed_by_id": 4, "changed_at": "...", "reason": "Claim submitted"},
  {"id": 12, "from_status": "SUBMITTED", "to_status": "UNDER_REVIEW", "changed_by_id": 2, "changed_at": "...", "reason": null},
  {"id": 13, "from_status": "UNDER_REVIEW", "to_status": "APPROVED", "changed_by_id": 2, "changed_at": "...", "reason": null}
]
```

## Reports

```bash
curl -s "$API/api/v1/reports/overview" \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```

```json
{
  "total_claims": 11,
  "total_claimed_amount": "102600.00",
  "total_approved_amount": "55100.00",
  "pending_claims": 6,
  "date_from": null,
  "date_to": null
}
```

```bash
curl -s "$API/api/v1/reports/claims-by-status" \
  -H "Authorization: Bearer $ADMIN_TOKEN"

curl -s "$API/api/v1/reports/claims-by-type" \
  -H "Authorization: Bearer $ADMIN_TOKEN"

curl -s "$API/api/v1/reports/reviewer-workload" \
  -H "Authorization: Bearer $ADMIN_TOKEN"

curl -s "$API/api/v1/reports/submissions?date_from=2026-11-01&date_to=2026-11-30" \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```

All reports accept optional `date_from`/`date_to` except reviewer workload;
submissions defaults to the last 30 days.

## Audit trail

```bash
curl -s "$API/api/v1/audit-logs?entity_type=CLAIM&entity_id=2&limit=5" \
  -H "Authorization: Bearer $ADMIN_TOKEN"
```

```json
{
  "items": [
    {
      "id": 13,
      "actor_id": 2,
      "action": "CLAIM_APPROVED",
      "entity_type": "CLAIM",
      "entity_id": 2,
      "old_values": {"status": "UNDER_REVIEW"},
      "new_values": {"status": "APPROVED", "approved_amount": "9000.00"},
      "reason": null,
      "created_at": "2026-11-19T20:55:52Z"
    }
  ],
  "total": 3,
  "limit": 5,
  "offset": 0
}
```

Audit records are readable only by admins. There are no update or delete
routes; attempts return 404/405 rather than exposing a writable endpoint.

## Error status codes

| Status | Meaning |
| --- | --- |
| 200 | Successful read/update/transition |
| 201 | Created |
| 401 | Missing, invalid or expired token; bad credentials |
| 403 | Authenticated but not allowed (role or ownership) |
| 404 | Entity not found / no route |
| 405 | Method not exposed on an existing path |
| 409 | Conflict, duplicate business key, invalid transition, closed claim |
| 422 | Request/schema/business validation failure |
| 503 | Readiness check failed (database unavailable) |
