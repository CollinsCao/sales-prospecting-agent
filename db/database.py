"""
SQLAlchemy engine and session management for PostgreSQL.
"""

from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session

from config import config

engine = create_engine(config.DATABASE_URL, pool_pre_ping=True, future=True)
SessionLocal = scoped_session(
    sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
)


def init_db():
    """Create all tables. Safe to call repeatedly (no-op if tables exist)."""
    from db.models import Base  # local import to avoid circular imports

    Base.metadata.create_all(bind=engine)


@contextmanager
def get_session():
    """Context manager that yields a session and guarantees commit/rollback/close."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
