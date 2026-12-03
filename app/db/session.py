"""SQLAlchemy engine and session management.

The engine is created once per process. ``pool_pre_ping`` avoids handing out
connections broken by database restarts, which is common in local Docker
setups and during deploys.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

settings = get_settings()

engine = (
    create_engine(
        settings.sqlalchemy_database_url,
        poolclass=NullPool,
        echo=settings.debug,
    )
    if settings.serverless
    else create_engine(
        settings.sqlalchemy_database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        echo=settings.debug,
    )
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a request-scoped session.

    The session is always closed. Services own transaction boundaries
    (commit/rollback) so that multi-step operations stay atomic.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
