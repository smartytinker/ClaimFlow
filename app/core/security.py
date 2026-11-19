"""Password hashing and JWT primitives.

Argon2id is used for password storage (memory-hard, no bcrypt 72-byte limit).
JWTs are signed with HS256 and contain only the subject, role and timing
claims; authorization decisions still reload the user from the database so
deactivated accounts lose access immediately.
"""

from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError
from app.models.user import User

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _password_hasher.check_needs_rehash(password_hash)


def create_access_token(user: User) -> tuple[str, int]:
    """Return ``(token, expires_in_seconds)`` for a user."""
    settings = get_settings()
    issued_at = datetime.now(UTC)
    expires_at = issued_at + timedelta(minutes=settings.access_token_expire_minutes)

    payload = {
        "sub": str(user.id),
        "role": user.role.value,
        "type": "access",
        "iat": issued_at,
        "exp": expires_at,
    }
    token = jwt.encode(
        payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
    )
    return token, settings.access_token_expire_minutes * 60


def decode_access_token(token: str) -> int:
    """Validate a token and return its user id.

    Raises ``AuthenticationError`` for expired, malformed or wrongly-typed
    tokens. The original cryptographic error is not exposed to clients.
    """
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid token.") from exc

    if payload.get("type") != "access":
        raise AuthenticationError("Invalid token type.")

    subject = payload.get("sub")
    try:
        return int(subject)
    except (TypeError, ValueError) as exc:
        raise AuthenticationError("Invalid token subject.") from exc
