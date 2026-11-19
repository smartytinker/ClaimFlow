"""Unit tests for password hashing and JWT helpers."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.enums import UserRole
from app.models.user import User


def make_user(user_id: int = 42) -> User:
    return User(
        id=user_id,
        email="user@example.com",
        full_name="Test User",
        password_hash="unused",
        role=UserRole.CUSTOMER,
    )


def test_password_hash_is_salted_and_verifiable() -> None:
    first = hash_password("SecretPass123!")
    second = hash_password("SecretPass123!")

    assert first != second
    assert "SecretPass123!" not in first
    assert verify_password("SecretPass123!", first)
    assert not verify_password("WrongPass123!", first)


def test_access_token_round_trip() -> None:
    user = make_user()

    token, expires_in = create_access_token(user)

    assert expires_in > 0
    assert decode_access_token(token) == user.id


def test_tampered_token_is_rejected() -> None:
    token, _ = create_access_token(make_user())

    with pytest.raises(AuthenticationError):
        decode_access_token(token + "tampered")


def test_expired_token_is_rejected() -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": "42",
            "role": "CUSTOMER",
            "type": "access",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(token)


def test_non_access_token_type_is_rejected() -> None:
    settings = get_settings()
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": "42",
            "role": "CUSTOMER",
            "type": "refresh",
            "iat": now,
            "exp": now + timedelta(minutes=5),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    with pytest.raises(AuthenticationError):
        decode_access_token(token)
