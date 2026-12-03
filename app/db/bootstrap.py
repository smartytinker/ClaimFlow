"""Database bootstrap for hosted demos.

``prepare_database`` applies Alembic migrations and seeds synthetic demo data
when the database is empty. ``reset_demo_data`` wipes every application table
and seeds again. Both take a PostgreSQL advisory lock so concurrent serverless
instances cannot migrate or seed at the same time.

Local development does not need this module: run ``alembic upgrade head`` and
``python -m scripts.seed_data`` as described in the README.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from alembic.config import Config
from sqlalchemy import text

from alembic import command
from app.db.base import Base
from app.db.session import engine

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# Arbitrary constant identifying ClaimFlow's bootstrap lock.
_LOCK_KEY = 4_281_337


@contextmanager
def _bootstrap_lock() -> Iterator[None]:
    with engine.connect() as conn:
        conn.execute(text("SELECT pg_advisory_lock(:key)"), {"key": _LOCK_KEY})
        try:
            yield
        finally:
            conn.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": _LOCK_KEY})
            conn.commit()


def _migrate() -> None:
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    command.upgrade(config, "head")


def _seed() -> None:
    from scripts.seed_data import seed

    seed()


def prepare_database() -> None:
    """Migrate to head and seed demo data if no users exist."""
    with _bootstrap_lock():
        _migrate()
        _seed()  # no-op when users already exist
    logger.info("Database prepared")


def reset_demo_data() -> None:
    """Delete all application data and seed the demo dataset again."""
    import app.models  # noqa: F401  (registers tables with metadata)

    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    with _bootstrap_lock():
        _migrate()
        with engine.begin() as conn:
            conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        _seed()
    logger.info("Demo data reset")
