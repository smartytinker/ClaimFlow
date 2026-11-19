"""Integration tests for customers and policies."""

import pytest
from fastapi.testclient import TestClient

from app.models.user import User
from tests.helpers import create_policy

pytestmark = pytest.mark.integration


def test_admin_creates_customer(client: TestClient, admin_headers) -> None:
    response = client.post(
        "/api/v1/customers",
        json={
            "full_name": "Alex Customer",
            "email": "alex@example.com",
            "phone": "555-0123",
        },
        headers=admin_headers,
    )

    assert response.status_code == 201
    assert response.json()["email"] == "alex@example.com"


def test_duplicate_customer_email_is_rejected(
    client: TestClient, admin_headers
) -> None:
    payload = {"full_name": "Alex Customer", "email": "alex@example.com"}
    assert (
        client.post(
            "/api/v1/customers", json=payload, headers=admin_headers
        ).status_code
        == 201
    )

    response = client.post("/api/v1/customers", json=payload, headers=admin_headers)

    assert response.status_code == 409


def test_customer_cannot_create_customers(client: TestClient, customer_headers) -> None:
    response = client.post(
        "/api/v1/customers",
        json={"full_name": "Self Made", "email": "self@example.com"},
        headers=customer_headers,
    )

    assert response.status_code == 403


def test_customer_list_only_returns_own_record(
    client: TestClient,
    customer_headers,
    customer_user: User,
    other_customer_user: User,
) -> None:
    response = client.get("/api/v1/customers", headers=customer_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == customer_user.customer.id


def test_customer_cannot_read_another_customer(
    client: TestClient, customer_headers, other_customer_user: User
) -> None:
    response = client.get(
        f"/api/v1/customers/{other_customer_user.customer.id}",
        headers=customer_headers,
    )

    assert response.status_code == 403


def test_admin_updates_customer(
    client: TestClient, admin_headers, customer_user
) -> None:
    response = client.patch(
        f"/api/v1/customers/{customer_user.customer.id}",
        json={"phone": "555-9999"},
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["phone"] == "555-9999"


def test_policy_creation_and_retrieval(
    client: TestClient, admin_headers, customer_user: User
) -> None:
    policy = create_policy(
        client,
        admin_headers,
        customer_id=customer_user.customer.id,
        policy_type="HEALTH",
    )

    response = client.get(f"/api/v1/policies/{policy['id']}", headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["policy_type"] == "HEALTH"


def test_policy_expiry_must_be_after_start(
    client: TestClient, admin_headers, customer_user: User
) -> None:
    response = client.post(
        "/api/v1/policies",
        json={
            "customer_id": customer_user.customer.id,
            "policy_number": "POL-BAD-DATES",
            "policy_type": "AUTO",
            "coverage_amount": "50000.00",
            "start_date": "2026-06-01",
            "expiry_date": "2026-01-01",
        },
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_policy_coverage_must_be_positive(
    client: TestClient, admin_headers, customer_user: User
) -> None:
    response = client.post(
        "/api/v1/policies",
        json={
            "customer_id": customer_user.customer.id,
            "policy_number": "POL-NEGATIVE",
            "policy_type": "AUTO",
            "coverage_amount": "-1.00",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
        },
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_policy_requires_existing_customer(client: TestClient, admin_headers) -> None:
    response = client.post(
        "/api/v1/policies",
        json={
            "customer_id": 999999,
            "policy_number": "POL-MISSING-CUSTOMER",
            "policy_type": "AUTO",
            "coverage_amount": "50000.00",
            "start_date": "2026-01-01",
            "expiry_date": "2027-01-01",
        },
        headers=admin_headers,
    )

    assert response.status_code == 404


def test_duplicate_policy_number_is_rejected(
    client: TestClient, admin_headers, customer_user: User
) -> None:
    payload = {
        "customer_id": customer_user.customer.id,
        "policy_number": "POL-DUPLICATE",
        "policy_type": "AUTO",
        "coverage_amount": "50000.00",
        "start_date": "2026-01-01",
        "expiry_date": "2027-01-01",
    }
    assert (
        client.post("/api/v1/policies", json=payload, headers=admin_headers).status_code
        == 201
    )

    response = client.post("/api/v1/policies", json=payload, headers=admin_headers)

    assert response.status_code == 409


def test_customer_cannot_see_other_policy(
    client: TestClient, admin_headers, customer_headers, other_customer_user: User
) -> None:
    policy = create_policy(
        client, admin_headers, customer_id=other_customer_user.customer.id
    )

    response = client.get(f"/api/v1/policies/{policy['id']}", headers=customer_headers)

    assert response.status_code == 403


def test_customer_policy_list_is_scoped(
    client: TestClient,
    admin_headers,
    customer_headers,
    customer_user: User,
    other_customer_user: User,
) -> None:
    create_policy(client, admin_headers, customer_id=customer_user.customer.id)
    create_policy(client, admin_headers, customer_id=other_customer_user.customer.id)

    response = client.get("/api/v1/policies", headers=customer_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["customer_id"] == customer_user.customer.id


def test_policy_update_validates_dates(
    client: TestClient, admin_headers, customer_user: User
) -> None:
    policy = create_policy(client, admin_headers, customer_id=customer_user.customer.id)

    response = client.patch(
        f"/api/v1/policies/{policy['id']}",
        json={"expiry_date": policy["start_date"]},
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
