"""Database engine and sessions. Postgres (Supabase) in production; tests use SQLite."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def make_engine(url: str) -> Engine:
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url.removeprefix("postgresql://")
    if url.startswith("sqlite"):
        return create_engine(url)
    # The pooler doesn't keep prepared statements between clients.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        connect_args={"prepare_threshold": None},
    )


@lru_cache
def get_engine() -> Engine:
    return make_engine(get_settings().database_url)


@contextmanager
def session(engine: Engine | None = None) -> Iterator[Session]:
    """One unit of work: committed on success, rolled back on error."""
    with Session(engine or get_engine(), expire_on_commit=False) as s, s.begin():
        yield s
