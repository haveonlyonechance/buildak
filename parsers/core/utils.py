from __future__ import annotations

import asyncio
import random
import re
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

T = TypeVar("T")

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def safe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None


def safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def clean_html(text: str) -> str:
    if not text:
        return ""
    return _HTML_TAG_RE.sub("", text).strip()


async def jittered_sleep(delay_range: tuple[float, float]) -> None:
    await asyncio.sleep(random.uniform(*delay_range))  # noqa: S311


async def async_retry(
    func: Callable[[], Awaitable[T]],
    *,
    retries: int,
    delay: float,
    logger: Any = None,
    on_error: str = "Retry",
) -> T | None:
    """Await `func` up to `retries` times with linear backoff.

    Returns the first successful result, or None if every attempt raised.
    Only sleeps between attempts, never after the last one.
    """
    for attempt in range(retries):
        try:
            return await func()
        except Exception as exc:
            if logger is not None:
                logger.warning("{} ({}/{}): {}", on_error, attempt + 1, retries, exc)
            if attempt < retries - 1:
                await asyncio.sleep(delay * (attempt + 1))
    return None
