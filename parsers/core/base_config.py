from __future__ import annotations

from dataclasses import dataclass, field

from core.settings import settings


@dataclass
class BaseSiteConfig:
    """Shared configuration for all site-specific parsers.

    Subclasses set `name`, `base_url`, and whatever site-specific fields they need.
    Browser and retry defaults live here so they stay consistent across sites.
    """

    name: str = "base"
    base_url: str = ""

    headless: bool = field(default_factory=lambda: settings.browser_headless)
    slow_mo_ms: int = 0
    viewport: dict[str, int] = field(default_factory=lambda: {"width": 1920, "height": 1080})
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/145.0.0.0 Safari/537.36"
    )
    locale: str = "ru-RU"

    page_load_timeout_ms: int = 30_000
    api_timeout_ms: int = 15_000
    max_retries: int = 3
    retry_delay_sec: float = 5.0
    request_delay_range: tuple[float, float] = (1.0, 3.0)

    max_concurrent_detail: int = 3
