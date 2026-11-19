"""Shared pytest fixtures.

Tests run against a dedicated PostgreSQL database (``claimflow_test`` by
default), created automatically. Each test executes inside an outer
transaction that is rolled back afterwards, so development data is never
touched.
"""

import os
import re

# Must be set before application modules import settings.
TEST_DB_NAME = os.environ.get("TEST_POSTGRES_DB", "claimflow_test")
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if TEST_DATABASE_URL:
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
else:
    os.environ["POSTGRES_DB"] = TEST_DB_NAME
    # Override any DATABASE_URL from .env so tests cannot reach dev data.
    os.environ["DATABASE_URL"] = ""
os.environ.setdefault("ENVIRONMENT", "test")

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.db.session import engine as app_engine
from app.db.session import get_db
from app.main import app
from app.models.customer import Customer
from app.models.enums import UserRole
from app.models.reviewer import Reviewer
from app.models.user import User

TEST_PASSWORD = "Password123!"


def _ensure_test_database() -> None:
    settings = get_settings()
    url = make_url(settings.sqlalchemy_database_url)
    database = url.database
    if not database or not re.fullmatch(r"[A-Za-z0-9_]+", database):
        raise RuntimeError(f"Unsafe test database name: {database!r}")
    if not database.endswith("_test"):
        raise RuntimeError(
            f"Refusing to run tests against non-test database {database!r}. "
            "Set TEST_POSTGRES_DB or TEST_DATABASE_URL to an isolated "
            "database whose name ends with '_test'."
        )

    admin_engine = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    try:
        with admin_engine.connect() as connection:
            exists = connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": database},
            )
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{database}"'))
    finally:
        admin_engine.dispose()


@pytest.fixture(scope="session")
def test_engine() -> Iterator:
    _ensure_test_database()

    import app.models  # noqa: F401  (register metadata)
    from app.db.base import Base

    Base.metadata.drop_all(app_engine)
    Base.metadata.create_all(app_engine)
    yield app_engine
    Base.metadata.drop_all(app_engine)


@pytest.fixture
def db_session(test_engine) -> Iterator[Session]:
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    def override_get_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def _make_user(
    db: Session,
    *,
    role: UserRole,
    email: str,
    full_name: str,
    password: str = TEST_PASSWORD,
) -> User:
    user = User(
        email=email,
        full_name=full_name,
        password_hash=hash_password(password),
        role=role,
    )
    db.add(user)
    db.flush()
    return user


@pytest.fixture
def admin_user(db_session: Session) -> User:
    return _make_user(
        db_session,
        role=UserRole.ADMIN,
        email="admin@claimflow.dev",
        full_name="Admin User",
    )


@pytest.fixture
def reviewer_user(db_session: Session) -> User:
    user = _make_user(
        db_session,
        role=UserRole.REVIEWER,
        email="reviewer@claimflow.dev",
        full_name="Riley Reviewer",
    )
    db_session.add(Reviewer(user_id=user.id, specialization="AUTO", is_active=True))
    db_session.flush()
    return user


@pytest.fixture
def customer_user(db_session: Session) -> User:
    user = _make_user(
        db_session,
        role=UserRole.CUSTOMER,
        email="customer@claimflow.dev",
        full_name="Casey Customer",
    )
    db_session.add(
        Customer(
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            phone="555-0100",
        )
    )
    db_session.flush()
    return user


@pytest.fixture
def other_customer_user(db_session: Session) -> User:
    user = _make_user(
        db_session,
        role=UserRole.CUSTOMER,
        email="other@claimflow.dev",
        full_name="Morgan Other",
    )
    db_session.add(
        Customer(
            user_id=user.id,
            full_name=user.full_name,
            email=user.email,
            phone="555-0199",
        )
    )
    db_session.flush()
    return user


@pytest.fixture
def auth_headers():
    def make(user: User) -> dict[str, str]:
        token, _ = create_access_token(user)
        return {"Authorization": f"Bearer {token}"}

    return make


@pytest.fixture
def admin_headers(admin_user: User, auth_headers) -> dict[str, str]:
    return auth_headers(admin_user)


@pytest.fixture
def reviewer_headers(reviewer_user: User, auth_headers) -> dict[str, str]:
    return auth_headers(reviewer_user)


@pytest.fixture
def customer_headers(customer_user: User, auth_headers) -> dict[str, str]:
    return auth_headers(customer_user)


@pytest.fixture
def other_customer_headers(other_customer_user: User, auth_headers) -> dict[str, str]:
    return auth_headers(other_customer_user)
