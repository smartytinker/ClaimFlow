"""Integration tests for admin user and reviewer management."""

import pytest
from fastapi.testclient import TestClient

from app.models.user import User
from tests.helpers import create_reviewer

pytestmark = pytest.mark.integration


def test_admin_lists_users(
    client: TestClient, admin_headers, customer_user: User, reviewer_user: User
) -> None:
    response = client.get("/api/v1/users", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 3
    roles = {item["role"] for item in body["items"]}
    assert {"ADMIN", "REVIEWER", "CUSTOMER"}.issubset(roles)


def test_admin_can_deactivate_and_reactivate_user(
    client: TestClient, admin_headers, customer_user: User
) -> None:
    deactivate = client.patch(
        f"/api/v1/users/{customer_user.id}/status",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert deactivate.status_code == 200
    assert deactivate.json()["is_active"] is False

    login = client.post(
        "/api/v1/auth/login",
        json={"email": customer_user.email, "password": "Password123!"},
    )
    assert login.status_code == 401

    reactivate = client.patch(
        f"/api/v1/users/{customer_user.id}/status",
        json={"is_active": True},
        headers=admin_headers,
    )
    assert reactivate.status_code == 200
    assert reactivate.json()["is_active"] is True


def test_admin_cannot_deactivate_self(
    client: TestClient, admin_headers, admin_user: User
) -> None:
    response = client.patch(
        f"/api/v1/users/{admin_user.id}/status",
        json={"is_active": False},
        headers=admin_headers,
    )

    assert response.status_code == 409


def test_admin_creates_reviewer(client: TestClient, admin_headers) -> None:
    reviewer = create_reviewer(
        client,
        admin_headers,
        email="new.reviewer@claimflow.dev",
    )

    assert reviewer["email"] == "new.reviewer@claimflow.dev"
    assert reviewer["is_active"] is True

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "new.reviewer@claimflow.dev",
            "password": "ReviewerPass123!",
        },
    )
    assert login.status_code == 200


def test_duplicate_reviewer_email_is_rejected(
    client: TestClient, admin_headers, reviewer_user: User
) -> None:
    response = client.post(
        "/api/v1/reviewers",
        json={
            "full_name": "Duplicate Reviewer",
            "email": reviewer_user.email,
            "password": "ReviewerPass123!",
        },
        headers=admin_headers,
    )

    assert response.status_code == 409


def test_customer_cannot_create_reviewer(client: TestClient, customer_headers) -> None:
    response = client.post(
        "/api/v1/reviewers",
        json={
            "full_name": "Rogue Reviewer",
            "email": "rogue@claimflow.dev",
            "password": "ReviewerPass123!",
        },
        headers=customer_headers,
    )

    assert response.status_code == 403


def test_admin_lists_and_updates_reviewers(
    client: TestClient, admin_headers, reviewer_user: User
) -> None:
    listed = client.get("/api/v1/reviewers", headers=admin_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    updated = client.patch(
        f"/api/v1/reviewers/{reviewer_user.reviewer.id}",
        json={"specialization": "HEALTH"},
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["specialization"] == "HEALTH"


def test_reviewer_can_list_reviewers_but_not_create(
    client: TestClient, reviewer_headers
) -> None:
    assert client.get("/api/v1/reviewers", headers=reviewer_headers).status_code == 200
    response = client.post(
        "/api/v1/reviewers",
        json={
            "full_name": "Nope",
            "email": "nope@claimflow.dev",
            "password": "ReviewerPass123!",
        },
        headers=reviewer_headers,
    )
    assert response.status_code == 403
