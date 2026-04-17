from __future__ import annotations

import asyncio
import json
from typing import Any, Literal, cast

from patchright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

from core.base_config import BaseSiteConfig
from core.logger import get_logger
from core.settings import settings

WaitUntil = Literal["commit", "domcontentloaded", "load", "networkidle"]

_SANDBOX_DISABLE_ARGS = (
    "--no-sandbox",
    "--disable-setuid-sandbox",
    "--disable-dev-shm-usage",
    "--disable-gpu",
)


class BrowserManager:
    """Wraps patchright lifecycle plus in-page `fetch` for API calls.

    Running API requests through `page.evaluate` rather than a plain HTTP client
    reuses the page's cookies, user-agent, CSRF token, and anti-bot fingerprint.
    """

    def __init__(self, config: BaseSiteConfig) -> None:
        self.config = config
        self.log = get_logger(config.name)

        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self.context: BrowserContext | None = None
        self.page: Page | None = None
        self.csrf_token: str | None = None

    async def start(self) -> None:
        self.log.info("Starting browser (headless={})", self.config.headless)
        self._pw = await async_playwright().start()

        launch_args: list[str] | None = (
            list(_SANDBOX_DISABLE_ARGS) if settings.browser_no_sandbox else None
        )

        self._browser = await self._pw.chromium.launch(
            headless=self.config.headless,
            slow_mo=self.config.slow_mo_ms,
            args=launch_args,
        )
        self.context = await self._browser.new_context(
            viewport=cast("Any", self.config.viewport),  # patchright wants ViewportSize
            user_agent=self.config.user_agent,
            locale=self.config.locale,
        )
        self.page = await self.context.new_page()

    async def close(self) -> None:
        try:
            if self.context:
                await self.context.close()
            if self._browser:
                await self._browser.close()
            if self._pw:
                await self._pw.stop()
        except Exception as exc:
            self.log.warning("Error while closing browser: {}", exc)

    async def goto(self, url: str, *, wait_until: WaitUntil = "domcontentloaded") -> bool:
        if self.page is None:
            raise RuntimeError("BrowserManager.start() must be called first")
        self.log.debug("GOTO {}", url)
        resp = await self.page.goto(
            url, wait_until=wait_until, timeout=self.config.page_load_timeout_ms
        )
        return bool(resp and resp.status == 200)

    async def extract_csrf(self) -> str | None:
        """Default strategy: read `meta[name=csrf-token]`. Override per site as needed."""
        if self.page is None:
            raise RuntimeError("BrowserManager.start() must be called first")
        try:
            token: str | None = await self.page.evaluate(
                """
                () => {
                    const m = document.querySelector('meta[name="csrf-token"]');
                    if (m) return m.content;
                    if (window.yii && window.yii.getCsrfToken) return window.yii.getCsrfToken();
                    return null;
                }
                """
            )
            if token:
                self.csrf_token = token
                self.log.info("CSRF acquired: {}...", token[:20])
            return token
        except Exception as exc:
            self.log.warning("CSRF extraction failed: {}", exc)
            return None

    async def api_request(
        self,
        url: str,
        *,
        method: str = "GET",
        data: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        """Run `fetch` from inside the page. Returns parsed JSON, text, or None."""
        if self.page is None:
            raise RuntimeError("BrowserManager.start() must be called first")

        headers: dict[str, str] = {
            "Accept": "application/json, text/plain, */*",
            "X-Requested-With": "XMLHttpRequest",
        }
        if self.csrf_token:
            headers["X-CSRF-Token"] = self.csrf_token
        if extra_headers:
            headers.update(extra_headers)

        for attempt in range(self.config.max_retries):
            try:
                if method.upper() == "GET":
                    response = await self.page.evaluate(
                        """
                        async ({url, headers}) => {
                            const r = await fetch(url, {headers, credentials: 'same-origin'});
                            return {status: r.status, body: await r.text()};
                        }
                        """,
                        {"url": url, "headers": headers},
                    )
                else:
                    body = "&".join(f"{k}={v}" for k, v in (data or {}).items())
                    response = await self.page.evaluate(
                        """
                        async ({url, headers, body}) => {
                            headers['Content-Type'] = 'application/x-www-form-urlencoded';
                            const r = await fetch(url, {method: 'POST', headers, body, credentials: 'same-origin'});
                            return {status: r.status, body: await r.text()};
                        }
                        """,
                        {"url": url, "headers": headers, "body": body},
                    )

                status = response["status"]
                if status == 200:
                    text = response["body"]
                    try:
                        return json.loads(text)
                    except json.JSONDecodeError:
                        return text
                if status == 429:
                    wait = self.config.retry_delay_sec * (attempt + 2)
                    self.log.warning("429 rate-limited, sleeping {}s", wait)
                    await asyncio.sleep(wait)
                else:
                    self.log.warning("{} returned {}", url, status)
                    await asyncio.sleep(self.config.retry_delay_sec)

            except Exception as exc:
                self.log.error(
                    "api_request failed ({}/{}): {}",
                    attempt + 1,
                    self.config.max_retries,
                    exc,
                )
                await asyncio.sleep(self.config.retry_delay_sec)

        return None
