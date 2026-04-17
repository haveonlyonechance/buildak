from __future__ import annotations

import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, cast

import asyncpg

from core.logger import get_logger
from core.schema import (
    ALLOWED_COUNTER_FIELDS,
    FINISH_PARSE_LOG_SQL,
    INCREMENT_PARSE_LOG_SQL,
    INSERT_PARSE_LOG_SQL,
    SCHEMA_SQL,
    UPSERT_LISTING_SQL,
)

log = get_logger("core")


def _to_asyncpg_dsn(url: str) -> str:
    """Strip the SQLAlchemy `+asyncpg` suffix so a URL works with raw asyncpg."""
    return re.sub(r"^postgresql\+asyncpg://", "postgresql://", url)


def _mask_password(url: str) -> str:
    return re.sub(r":([^:@/]+)@", ":***@", url)


class DatabaseManager:
    def __init__(self, url: str, *, min_size: int = 2, max_size: int = 10) -> None:
        self._url = _to_asyncpg_dsn(url)
        self._min = min_size
        self._max = max_size
        self._pool: asyncpg.Pool | None = None

    async def connect(self) -> None:
        if self._pool is not None:
            return
        log.info("Opening connection pool: {}", _mask_password(self._url))
        self._pool = await asyncpg.create_pool(
            dsn=self._url,
            min_size=self._min,
            max_size=self._max,
            command_timeout=60,
        )

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None

    async def init_schema(self) -> None:
        log.info("Applying schema")
        await self.execute(SCHEMA_SQL)

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[asyncpg.Connection]:
        if self._pool is None:
            raise RuntimeError("DatabaseManager.connect() must be called first")
        async with self._pool.acquire() as conn:
            yield conn

    async def execute(self, sql: str, *args: Any) -> str:
        async with self.acquire() as conn:
            return cast(str, await conn.execute(sql, *args))

    async def executemany(self, sql: str, args_iter: list[tuple[Any, ...]]) -> None:
        async with self.acquire() as conn:
            await conn.executemany(sql, args_iter)

    async def fetch(self, sql: str, *args: Any) -> list[asyncpg.Record]:
        async with self.acquire() as conn:
            return cast("list[asyncpg.Record]", await conn.fetch(sql, *args))

    async def fetchrow(self, sql: str, *args: Any) -> asyncpg.Record | None:
        async with self.acquire() as conn:
            return await conn.fetchrow(sql, *args)

    async def fetchval(self, sql: str, *args: Any) -> Any:
        async with self.acquire() as conn:
            return await conn.fetchval(sql, *args)

    async def upsert_listing(
        self,
        *,
        name: str,
        location_group: str | None,
        admin_area: str | None,
        district: str | None,
        developer: str | None,
        rooms: int,
        area_m2: float,
        price_rub: int,
        price_per_m2: float | None,
        source: str,
        url: str | None,
        image_urls: list[str] | None = None,
    ) -> int:
        return cast(
            int,
            await self.fetchval(
                UPSERT_LISTING_SQL,
                name,
                location_group,
                admin_area,
                district,
                developer,
                rooms,
                area_m2,
                price_rub,
                price_per_m2,
                source,
                url,
                image_urls or [],
            ),
        )

    async def start_parse_log(self, site: str) -> int:
        return cast(int, await self.fetchval(INSERT_PARSE_LOG_SQL, site))

    async def finish_parse_log(self, log_id: int, status: str) -> None:
        await self.execute(FINISH_PARSE_LOG_SQL, log_id, status)

    async def increment_parse_log(self, log_id: int, field: str, by: int = 1) -> None:
        if field not in ALLOWED_COUNTER_FIELDS:
            raise ValueError(f"Field {field!r} is not in ALLOWED_COUNTER_FIELDS")
        sql = INCREMENT_PARSE_LOG_SQL.format(field=field)
        await self.execute(sql, log_id, by)
