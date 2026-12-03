"""Tests for application configuration."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def build_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "postgres_user": "user",
        "postgres_password": "secret",
        "postgres_host": "db",
        "postgres_port": 5432,
        "postgres_db": "claimflow",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_database_url_is_assembled_from_parts() -> None:
    settings = build_settings(postgres_password="p@ss:word")

    assert (
        settings.sqlalchemy_database_url
        == "postgresql+psycopg://user:p%40ss%3Aword@db:5432/claimflow"
    )


def test_explicit_database_url_takes_precedence() -> None:
    url = "postgresql+psycopg://other:other@localhost:5555/other_db"
    settings = build_settings(database_url=url)

    assert settings.sqlalchemy_database_url == url


def test_invalid_port_is_rejected() -> None:
    with pytest.raises(ValidationError):
        build_settings(postgres_port=70000)


@pytest.mark.parametrize(
    "raw",
    [
        "postgres://u:p@host.neon.tech/db?sslmode=require",
        "postgresql://u:p@host.neon.tech/db?sslmode=require",
    ],
)
def test_managed_provider_urls_use_psycopg_driver(raw: str) -> None:
    settings = build_settings(database_url=raw)

    assert (
        settings.sqlalchemy_database_url
        == "postgresql+psycopg://u:p@host.neon.tech/db?sslmode=require"
    )


def test_empty_database_url_falls_back_to_parts() -> None:
    settings = build_settings(database_url="")

    assert settings.sqlalchemy_database_url.endswith("@db:5432/claimflow")
