"""Helpers for building API fixtures in integration tests."""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient


def today() -> date:
    return datetime.now(UTC).date()


def create_policy(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    customer_id: int,
    policy_type: str = "AUTO",
    coverage_amount: str = "100000.00",
    start_date: date | None = None,
    expiry_date: date | None = None,
    status: str = "ACTIVE",
    policy_number: str | None = None,
) -> dict:
    payload = {
        "customer_id": customer_id,
        "policy_number": policy_number or f"POL-{uuid4().hex[:10].upper()}",
        "policy_type": policy_type,
        "coverage_amount": coverage_amount,
        "start_date": (start_date or (today() - timedelta(days=30))).isoformat(),
        "expiry_date": (expiry_date or (today() + timedelta(days=365))).isoformat(),
        "status": status,
    }
    response = client.post("/api/v1/policies", json=payload, headers=admin_headers)
    assert response.status_code == 201, response.text
    return response.json()


def create_claim(
    client: TestClient,
    headers: dict[str, str],
    *,
    policy_id: int,
    customer_id: int | None = None,
    claim_type: str = "AUTO",
    description: str = "Vehicle damage from a collision at an intersection.",
    claimed_amount: str = "1500.00",
    incident_date: date | None = None,
) -> dict:
    payload = {
        "policy_id": policy_id,
        "claim_type": claim_type,
        "description": description,
        "claimed_amount": claimed_amount,
        "incident_date": (incident_date or (today() - timedelta(days=2))).isoformat(),
    }
    if customer_id is not None:
        payload["customer_id"] = customer_id
    response = client.post("/api/v1/claims", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def create_reviewer(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    email: str | None = None,
    full_name: str = "Riley Reviewer",
) -> dict:
    response = client.post(
        "/api/v1/reviewers",
        json={
            "full_name": full_name,
            "email": email or f"reviewer-{uuid4().hex[:8]}@claimflow.dev",
            "password": "ReviewerPass123!",
            "specialization": "AUTO",
        },
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    return response.json()
