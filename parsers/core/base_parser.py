from __future__ import annotations

from abc import ABC, abstractmethod

from core.base_config import BaseSiteConfig
from core.browser import BrowserManager
from core.database import DatabaseManager
from core.image_downloader import ImageDownloader
from core.logger import get_logger
from core.minio_storage import MinioStorage


class BaseParser(ABC):
    """Template for per-site parsers.

    Subclasses implement `parse_catalog` and `parse_details`; lifecycle
    (browser startup, image downloader wiring, parse-log bookkeeping,
    teardown) lives here so every site behaves the same way.
    """

    def __init__(
        self,
        config: BaseSiteConfig,
        db: DatabaseManager,
        storage: MinioStorage,
    ) -> None:
        self.config = config
        self.db = db
        self.storage = storage
        self.log = get_logger(config.name)
        self.browser = BrowserManager(config)
        self.parse_log_id: int | None = None
        self.images: ImageDownloader | None = None

    @abstractmethod
    async def parse_catalog(self, max_pages: int | None = None) -> int: ...

    @abstractmethod
    async def parse_details(self, limit: int | None = None) -> int: ...

    async def prepare(self) -> None:
        """Post-startup hook. Default: open base URL and extract CSRF."""
        await self.browser.goto(self.config.base_url)
        await self.browser.extract_csrf()

    async def run(
        self,
        *,
        catalog_pages: int | None = None,
        detail_limit: int | None = None,
        catalog_only: bool = False,
        details_only: bool = False,
    ) -> None:
        self.parse_log_id = await self.db.start_parse_log(self.config.name)
        self.log.info("parse_log #{} started", self.parse_log_id)

        try:
            await self.browser.start()
            if self.browser.context is None:
                raise RuntimeError("Browser context was not initialised")
            self.images = ImageDownloader(
                self.browser.context,
                self.storage,
                source=self.config.name,
            )
            await self.prepare()

            if not details_only:
                items = await self.parse_catalog(max_pages=catalog_pages)
                self.log.success("Catalog finished: {} items", items)

            if not catalog_only:
                details = await self.parse_details(limit=detail_limit)
                self.log.success("Details finished: {} pages", details)

            await self.db.finish_parse_log(self.parse_log_id, "done")

        except Exception as exc:
            self.log.exception("Parser crashed: {}", exc)
            await self.db.finish_parse_log(self.parse_log_id, f"error: {str(exc)[:200]}")
            raise
        finally:
            await self.browser.close()

    async def increment_counter(self, field: str, by: int = 1) -> None:
        if self.parse_log_id is None:
            return
        try:
            await self.db.increment_parse_log(self.parse_log_id, field, by)
        except Exception as exc:
            self.log.warning("Counter {} update failed: {}", field, exc)
