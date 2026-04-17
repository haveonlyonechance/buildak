from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings


def _engine_kwargs(url: str, *, pool_size: int, max_overflow: int) -> dict[str, Any]:
    """SQLite has no real connections to pool; passing pool_size to it errors out."""
    if url.startswith("sqlite"):
        return {"poolclass": NullPool}
    return {"pool_size": pool_size, "max_overflow": max_overflow, "pool_pre_ping": True}


engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    **_engine_kwargs(settings.database_url, pool_size=10, max_overflow=20),
)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

parsers_engine = create_async_engine(
    settings.parsers_database_url,
    echo=settings.debug,
    isolation_level="AUTOCOMMIT",
    **_engine_kwargs(settings.parsers_database_url, pool_size=5, max_overflow=10),
)
parsers_session = async_sessionmaker(parsers_engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Session for the application database (users, swipes, searches)."""
    async with async_session() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


async def get_parsers_db() -> AsyncIterator[AsyncSession]:
    """Read-only session for the parsers database (real_estate_listings)."""
    async with parsers_session() as session:
        yield session
