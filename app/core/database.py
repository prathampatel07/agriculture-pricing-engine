from collections.abc import Generator
from functools import lru_cache
from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.settings import load_settings


class Base(DeclarativeBase):
    """Base declarative class for SQLAlchemy ORM models."""


def _ensure_sqlite_directory(database_url: str) -> None:
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return

    raw_path = database_url[len(prefix) :]
    if not raw_path or raw_path == ":memory:" or raw_path.startswith("file:"):
        return

    Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine configured cleanly for SQLite or other DBs."""

    _ensure_sqlite_directory(database_url)
    connect_args = (
        {"check_same_thread": False}
        if database_url.startswith("sqlite")
        else {}
    )
    return create_engine(
        database_url,
        connect_args=connect_args,
        future=True,
    )


@lru_cache(maxsize=8)
def get_engine(database_url: str | None = None) -> Engine:
    """Return a cached SQLAlchemy engine for the configured database URL."""

    url = database_url or load_settings().database_url
    return create_db_engine(url)


def get_session_factory(
    database_url: str | None = None,
) -> sessionmaker[Session]:
    """Return a sessionmaker bound to the target database engine."""

    return sessionmaker(
        bind=get_engine(database_url),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def init_db(engine: Engine | None = None) -> None:
    """Create database tables if they do not already exist."""

    # Import models so SQLAlchemy registers metadata before create_all.
    from app.models import pricing_record  # noqa: F401

    target_engine = engine or get_engine()
    Base.metadata.create_all(bind=target_engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session per request."""

    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
