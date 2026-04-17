from __future__ import annotations

import asyncio
import re

import pytest

from core.database import _mask_password, _to_asyncpg_dsn
from core.schema import ALLOWED_COUNTER_FIELDS, INCREMENT_PARSE_LOG_SQL
from core.utils import async_retry, clean_html, safe_float, safe_int


class TestSafeInt:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [("42", 42), (42, 42), (42.9, 42), ("-1", -1), (None, None), ("abc", None), ([], None)],
    )
    def test_coercion(self, value: object, expected: int | None) -> None:
        assert safe_int(value) == expected


class TestSafeFloat:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [("3.14", 3.14), (2, 2.0), ("1e3", 1000.0), (None, None), ("x", None)],
    )
    def test_coercion(self, value: object, expected: float | None) -> None:
        assert safe_float(value) == expected


class TestCleanHtml:
    def test_strips_tags(self) -> None:
        assert clean_html("<p>Hello <b>world</b></p>") == "Hello world"

    def test_empty(self) -> None:
        assert clean_html("") == ""

    def test_plain_text_unchanged(self) -> None:
        assert clean_html("plain text") == "plain text"


class TestDsnHelpers:
    def test_asyncpg_prefix_stripped(self) -> None:
        result = _to_asyncpg_dsn("postgresql+asyncpg://u:p@h/db")
        assert result == "postgresql://u:p@h/db"

    def test_plain_dsn_unchanged(self) -> None:
        assert _to_asyncpg_dsn("postgresql://u:p@h/db") == "postgresql://u:p@h/db"

    def test_password_masked(self) -> None:
        masked = _mask_password("postgresql://user:hunter2@host:5432/db")
        assert "hunter2" not in masked
        assert "***" in masked


class TestParseLogIncrementSql:
    def test_whitelist_matches_sql_template(self) -> None:
        for field in ALLOWED_COUNTER_FIELDS:
            rendered = INCREMENT_PARSE_LOG_SQL.format(field=field)
            assert field in rendered
            assert "$1" in rendered and "$2" in rendered

    def test_whitelist_blocks_injection(self) -> None:
        """Field names must match identifiers only, preventing SQL injection."""
        identifier_re = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
        for field in ALLOWED_COUNTER_FIELDS:
            assert identifier_re.match(field)


class TestAsyncRetry:
    async def test_returns_result_on_first_success(self) -> None:
        async def ok() -> int:
            return 42

        assert await async_retry(ok, retries=3, delay=0) == 42

    async def test_retries_until_success(self) -> None:
        attempts = 0

        async def flaky() -> str:
            nonlocal attempts
            attempts += 1
            if attempts < 3:
                raise RuntimeError("not yet")
            return "ok"

        assert await async_retry(flaky, retries=5, delay=0) == "ok"
        assert attempts == 3

    async def test_returns_none_after_exhausting_retries(self) -> None:
        async def always_fails() -> None:
            raise RuntimeError("nope")

        assert await async_retry(always_fails, retries=2, delay=0) is None

    async def test_sleeps_between_attempts(self, monkeypatch: pytest.MonkeyPatch) -> None:
        sleeps: list[float] = []

        async def fake_sleep(seconds: float) -> None:
            sleeps.append(seconds)

        monkeypatch.setattr(asyncio, "sleep", fake_sleep)

        async def always_fails() -> None:
            raise RuntimeError("nope")

        await async_retry(always_fails, retries=3, delay=0.5)
        assert sleeps == [0.5, 1.0]  # linear backoff, nothing after final attempt
