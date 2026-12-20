"""Database engine and session lifecycle management."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def normalize_database_url(database_url: str) -> str:
    """Normalize Neon/PaaS postgres:// or bare postgresql:// URLs to psycopg2 for SQLAlchemy 2.x."""
    raw = (database_url or "").strip()
    if raw.startswith("postgres://"):
        return "postgresql+psycopg2://" + raw[len("postgres://") :]
    if raw.startswith("postgresql://"):
        return "postgresql+psycopg2://" + raw[len("postgresql://") :]
    return raw


@lru_cache(maxsize=4)
def get_cached_engine(database_url: str) -> Engine:
    """Create and cache a SQLAlchemy engine tuned for SQLite offline or serverless/pooled PostgreSQL."""
    normalized_url = normalize_database_url(database_url)
    is_sqlite = normalized_url.startswith("sqlite")
    if is_sqlite:
        return create_engine(
            normalized_url,
            pool_pre_ping=True,
            future=True,
            connect_args={"check_same_thread": False},
        )
    return create_engine(
        normalized_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=30,
        pool_recycle=280,  # Recycle connections before Neon/serverless 5-min idle suspend.
        future=True,
    )


def create_db_engine(database_url: str | None = None) -> Engine:
    """Resolve database URL and return configured SQLAlchemy engine."""
    url = database_url if database_url is not None else get_settings().database_url
    if not url:
        raise RuntimeError(
            "DATABASE_URL is not configured. Copy .env.example to .env and set local PostgreSQL settings."
        )
    return get_cached_engine(url)


def get_session_factory(database_url: str | None = None) -> sessionmaker[Session]:
    """Build a SQLAlchemy sessionmaker bound to the configured engine."""
    engine = create_db_engine(database_url)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def check_database_connection(database_url: str | None = None) -> tuple[bool, str]:
    """Probe database reachability without exposing credentials."""
    url = database_url if database_url is not None else get_settings().database_url
    if not url:
        return False, "not_configured"
    try:
        engine = create_db_engine(url)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "connected"
    except Exception:
        return False, "unreachable"


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    session_local = get_session_factory()
    db = session_local()
    try:
        yield db
    finally:
        db.close()
