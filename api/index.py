"""Vercel entry point for the ClaimFlow API.

Vercel runs this file as a Python function. On a cold start it applies
Alembic migrations and seeds the synthetic demo dataset if the database is
empty (both under a PostgreSQL advisory lock), then serves the FastAPI app.
The database URL comes from DATABASE_URL, which the Neon integration sets.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db.bootstrap import prepare_database  # noqa: E402
from app.main import app  # noqa: E402

prepare_database()

__all__ = ["app"]
