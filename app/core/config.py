"""Application configuration.

Settings are read from environment variables and, for local development, a
``.env`` file in the working directory. Environment variables always win over
values in ``.env``.
"""

from functools import lru_cache
from typing import Literal
from urllib.parse import quote

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["local", "test", "staging", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ClaimFlow"
    environment: Environment = "local"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    postgres_user: str = "claimflow"
    postgres_password: str = "claimflow"
    postgres_host: str = "localhost"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str = "claimflow"

    # Optional full SQLAlchemy URL. When set it takes precedence over the
    # individual POSTGRES_* values, which is useful for managed databases.
    database_url: str | None = None

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str | None) -> str | None:
        """Accept the ``postgres://`` / ``postgresql://`` URLs that managed
        providers (Neon, Vercel Postgres, Heroku) hand out, and point them at
        the psycopg 3 driver this project installs."""
        if not value:
            return None
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    # Serverless platforms (Vercel sets VERCEL=1) freeze idle instances, so
    # pooled connections would go stale; use one connection per request.
    serverless: bool = Field(default=False, validation_alias="VERCEL")

    # When set, POST /internal/demo/reset with this bearer token wipes the
    # database and re-seeds synthetic demo data (used by the hosted demo's
    # scheduled reset). Unset in normal deployments: the route returns 404.
    demo_reset_token: str | None = Field(default=None, validation_alias="CRON_SECRET")

    jwt_secret_key: str = "dev-only-change-me-please-use-32-bytes-minimum"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60, gt=0, le=10080)

    @property
    def sqlalchemy_database_url(self) -> str:
        """Build a SQLAlchemy URL, escaping credentials safely."""
        if self.database_url:
            return self.database_url

        user = quote(self.postgres_user, safe="")
        password = quote(self.postgres_password, safe="")
        return (
            f"postgresql+psycopg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings singleton.

    Cached so that the same settings (and parsed environment) are shared by
    the application and Alembic. Tests that need different values should call
    ``get_settings.cache_clear()`` or instantiate ``Settings`` directly.
    """
    return Settings()
