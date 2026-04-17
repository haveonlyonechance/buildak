from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from typing import Any
from unittest.mock import AsyncMock

import pytest

os.environ.setdefault("GROQ_API_KEY", "test-groq-key")
os.environ.setdefault("JWT_SECRET", "0" * 64)
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("PARSERS_DATABASE_URL", "sqlite+aiosqlite:///:memory:")

from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.ext.compiler import compiles


@compiles(ARRAY, "sqlite")
def _render_array_as_text(type_, compiler, **kw):  # type: ignore[no-untyped-def]
    return "TEXT"


@compiles(JSONB, "sqlite")
def _render_jsonb_as_text(type_, compiler, **kw):  # type: ignore[no-untyped-def]
    return "TEXT"


@compiles(UUID, "sqlite")
def _render_uuid_as_text(type_, compiler, **kw):  # type: ignore[no-untyped-def]
    return "TEXT"


@pytest.fixture(scope="session")
def event_loop() -> Iterator[asyncio.AbstractEventLoop]:
    loop = asyncio.new_event_loop()
    try:
        yield loop
    finally:
        loop.close()


@pytest.fixture
async def app_with_sqlite() -> AsyncIterator[Any]:
    """FastAPI app wired to an in-memory SQLite backing store for both sessions."""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from app.core.database import get_db, get_parsers_db
    from app.main import create_app
    from app.models import Base

    app_engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    parsers_engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async with app_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with parsers_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    app_session = async_sessionmaker(app_engine, expire_on_commit=False)
    parsers_session = async_sessionmaker(parsers_engine, expire_on_commit=False)

    async def _get_db():
        async with app_session() as session:
            yield session

    async def _get_parsers_db():
        async with parsers_session() as session:
            yield session

    application = create_app()
    application.dependency_overrides[get_db] = _get_db
    application.dependency_overrides[get_parsers_db] = _get_parsers_db

    yield application

    await app_engine.dispose()
    await parsers_engine.dispose()


@pytest.fixture
async def client(app_with_sqlite: Any) -> AsyncIterator[Any]:
    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(
        transport=ASGITransport(app=app_with_sqlite),
        base_url="http://test",
    ) as ac:
        yield ac


@pytest.fixture
def mock_parse_prompt(monkeypatch: pytest.MonkeyPatch) -> AsyncMock:
    """Stub ai_service.parse_prompt so tests never hit the network."""
    from app.schemas import ParsedSearchParams
    from app.services import ai_service, search_service

    mock = AsyncMock(return_value=ParsedSearchParams())
    monkeypatch.setattr(ai_service, "parse_prompt", mock)
    monkeypatch.setattr(search_service, "parse_prompt", mock)
    return mock
