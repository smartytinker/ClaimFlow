"""Integration tests for reports and the immutable audit trail."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.models.user import User
from tests.helpers import create_claim, create_policy, today

pytestmark = pytest.mark.integration


@pytest.fixture
def report_data(
    client: TestClient,
    admin_headers,
    customer_headers,
    reviewer_headers,
    reviewer_user: User,
    customer_user: User,
) -> dict:
    policy = create_policy(client, admin_headers, customer_id=customer_user.customer.id)
    approved_claim = create_claim(
        client,
        customer_headers,
        policy_id=policy["id"],
        claimed_amount="1000.00",
    )
    pending_claim = create_claim(
        client,
        customer_headers,
        policy_id=policy["id"],
        claimed_amount="500.00",
        incident_date=today() - timedelta(days=5),
    )

    client.post(
        f"/api/v1/claims/{approved_claim['id']}/assign",
        json={"reviewer_id": reviewer_user.reviewer.id},
        headers=admin_headers,
    )
    client.post(
        f"/api/v1/claims/{approved_claim['id']}/transition",
        json={"to_status": "UNDER_REVIEW"},
        headers=reviewer_headers,
    )
    client.post(
        f"/api/v1/claims/{approved_claim['id']}/transition",
        json={"to_status": "APPROVED", "approved_amount": "900.00"},
        headers=reviewer_headers,
    )
    client.post(
        f"/api/v1/claims/{pending_claim['id']}/assign",
        json={"reviewer_id": reviewer_user.reviewer.id},
        headers=admin_headers,
    )
    return {
        "policy": policy,
        "approved": approved_claim,
        "pending": pending_claim,
        "reviewer": reviewer_user,
    }


def test_overview_aggregates(
    client: TestClient, admin_headers, report_data: dict
) -> None:
    response = client.get("/api/v1/reports/overview", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total_claims"] == 2
    assert body["total_claimed_amount"] == "1500.00"
    assert body["total_approved_amount"] == "900.00"
    assert body["pending_claims"] == 1


def test_claims_by_status(client: TestClient, admin_headers, report_data: dict) -> None:
    response = client.get("/api/v1/reports/claims-by-status", headers=admin_headers)

    assert response.status_code == 200
    rows = {row["status"]: row for row in response.json()}
    assert rows["APPROVED"]["claims"] == 1
    assert rows["APPROVED"]["claimed_amount"] == "1000.00"
    assert rows["SUBMITTED"]["claims"] == 1
    assert rows["REJECTED"]["claims"] == 0


def test_claims_by_type(client: TestClient, admin_headers, report_data: dict) -> None:
    response = client.get("/api/v1/reports/claims-by-type", headers=admin_headers)

    assert response.status_code == 200
    rows = {row["claim_type"]: row for row in response.json()}
    assert rows["AUTO"]["claims"] == 2
    assert rows["AUTO"]["claimed_amount"] == "1500.00"


def test_reviewer_workload_report(
    client: TestClient, admin_headers, report_data: dict
) -> None:
    response = client.get("/api/v1/reports/reviewer-workload", headers=admin_headers)

    assert response.status_code == 200
    row = next(
        item
        for item in response.json()
        if item["reviewer_id"] == report_data["reviewer"].reviewer.id
    )
    # The approved claim is closed; the submitted one is still active.
    assert row["active_claims"] == 1


def test_daily_submissions(
    client: TestClient, admin_headers, report_data: dict
) -> None:
    response = client.get(
        "/api/v1/reports/submissions",
        params={"date_from": today().isoformat(), "date_to": today().isoformat()},
        headers=admin_headers,
    )

    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 1
    assert rows[0]["claims"] == 2
    assert rows[0]["claimed_amount"] == "1500.00"


def test_date_filter_applies_to_overview(
    client: TestClient, admin_headers, report_data: dict
) -> None:
    tomorrow = (today() + timedelta(days=1)).isoformat()
    response = client.get(
        "/api/v1/reports/overview",
        params={"date_from": tomorrow, "date_to": tomorrow},
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["total_claims"] == 0


def test_invalid_date_range_is_rejected(client: TestClient, admin_headers) -> None:
    response = client.get(
        "/api/v1/reports/overview",
        params={"date_from": "2026-12-31", "date_to": "2026-01-01"},
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_customer_cannot_access_reports(client: TestClient, customer_headers) -> None:
    response = client.get("/api/v1/reports/overview", headers=customer_headers)

    assert response.status_code == 403


def test_audit_trail_is_admin_only(
    client: TestClient,
    admin_headers,
    customer_headers,
    report_data: dict,
) -> None:
    forbidden = client.get("/api/v1/audit-logs", headers=customer_headers)
    assert forbidden.status_code == 403

    response = client.get(
        "/api/v1/audit-logs",
        params={
            "entity_type": "CLAIM",
            "entity_id": report_data["approved"]["id"],
        },
        headers=admin_headers,
    )
    assert response.status_code == 200
    actions = {item["action"] for item in response.json()["items"]}
    assert {"CLAIM_CREATED", "CLAIM_ASSIGNED", "CLAIM_APPROVED"}.issubset(actions)


def test_audit_records_cannot_be_modified(
    client: TestClient, admin_headers, report_data: dict
) -> None:
    logs = client.get("/api/v1/audit-logs", headers=admin_headers).json()
    log_id = logs["items"][0]["id"]

    put = client.put(f"/api/v1/audit-logs/{log_id}", json={}, headers=admin_headers)
    delete = client.delete(f"/api/v1/audit-logs/{log_id}", headers=admin_headers)
    # No update/delete route exists; Starlette reports the unmatched method
    # as 404 rather than exposing a writable endpoint.
    assert put.status_code in {404, 405}
    assert delete.status_code in {404, 405}
