"""Integration tests for registration, login and authorization."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.enums import UserRole
from app.models.user import User

pytestmark = pytest.mark.integration


def register_payload(email: str = "new.customer@example.com") -> dict:
    return {
        "full_name": "New Customer",
        "email": email,
        "password": "StrongPass123!",
        "phone": "555-0111",
    }


def test_register_creates_customer_account(
    client: TestClient, db_session: Session
) -> None:
    response = client.post("/api/v1/auth/register", json=register_payload())

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.customer@example.com"
    assert body["role"] == "CUSTOMER"
    assert "password" not in body
    assert "password_hash" not in body

    user = db_session.query(User).filter_by(email="new.customer@example.com").one()
    assert user.customer is not None
    assert user.customer.phone == "555-0111"


def test_register_rejects_duplicate_email(client: TestClient) -> None:
    payload = register_payload("duplicate@example.com")
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201

    response = client.post("/api/v1/auth/register", json=payload)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_register_rejects_weak_password(client: TestClient) -> None:
    payload = register_payload("weak@example.com")
    payload["password"] = "short"

    response = client.post("/api/v1/auth/register", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "request_validation_error"
    # Validation details never echo the submitted input values.
    assert all(
        set(detail) == {"field", "message", "type"}
        for detail in response.json()["error"]["details"]
    )
    assert '"input"' not in response.text


def test_register_rejects_privileged_role_field(client: TestClient) -> None:
    payload = register_payload("sneaky@example.com")
    payload["role"] = "ADMIN"

    response = client.post("/api/v1/auth/register", json=payload)

    assert response.status_code == 422


def test_login_returns_working_token(client: TestClient) -> None:
    payload = register_payload("login@example.com")
    client.post("/api/v1/auth/register", json=payload)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": payload["email"], "password": payload["password"]},
    )

    assert response.status_code == 200
    token = response.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == payload["email"]


def test_login_rejects_wrong_password(client: TestClient, customer_user: User) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": customer_user.email, "password": "WrongPassword123!"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_login_rejects_unknown_email(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "Whatever123!"},
    )

    assert response.status_code == 401


def test_inactive_user_cannot_use_token(
    client: TestClient, db_session: Session, auth_headers
) -> None:
    user = User(
        email="inactive@example.com",
        full_name="Inactive User",
        password_hash=hash_password("StrongPass123!"),
        role=UserRole.CUSTOMER,
        is_active=False,
    )
    db_session.add(user)
    db_session.flush()

    response = client.get("/api/v1/auth/me", headers=auth_headers(user))

    assert response.status_code == 401


def test_me_requires_authentication(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_me_rejects_invalid_token(client: TestClient) -> None:
    response = client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-token"}
    )

    assert response.status_code == 401


def test_customer_cannot_access_admin_user_list(
    client: TestClient, customer_headers: dict[str, str]
) -> None:
    response = client.get("/api/v1/users", headers=customer_headers)

    assert response.status_code == 403
