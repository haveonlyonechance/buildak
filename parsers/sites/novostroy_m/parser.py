from __future__ import annotations

from typing import Any

from core.base_parser import BaseParser
from core.utils import jittered_sleep, safe_float, safe_int

from .config import NovostroyMConfig


_ADMIN_AREA_TO_GROUP: dict[str, str] = {
    "ЦАО": "центр",
    "САО": "север",
    "СВАО": "север",
    "СЗАО": "север",
    "ВАО": "восток",
    "ЮВАО": "восток",
    "ЗАО": "запад",
    "ЮЗАО": "запад",
    "ЮАО": "юг",
    "ТиНАО": "юг",
    "НАО": "юг",
    "ЗелАО": "север",
}

# Студия = 0, чтобы отличать от NULL и от однушки.
_ROOM_MAP: dict[str, int] = {
    "Студия": 0,
    "1 комн.": 1,
    "2 комн.": 2,
    "3 комн.": 3,
    "4 комн.": 4,
    "5 комн.": 5,
}


class NovostroyMParser(BaseParser):
    config: NovostroyMConfig

    async def parse_catalog(self, max_pages: int | None = None) -> int:
        self.log.info("Parsing novostroy-m catalog")

        url = (
            f"{self.config.base_url}{self.config.api_find_novos}"
            f"?typeVersion=beta&urlListing=%2Fbaza"
        )
        first = await self.browser.api_request(url)
        if not isinstance(first, dict):
            self.log.error("First catalog page request failed")
            return 0

        total_pages = first.get("pageCount", 0)
        total_items = first.get("allCount", 0)
        self.log.info("Catalog: {} items across {} pages", total_items, total_pages)

        if max_pages:
            total_pages = min(total_pages, max_pages)

        count = await self._save_catalog_page(first)

        for page_num in range(2, total_pages + 1):
            await jittered_sleep(self.config.request_delay_range)
            page_url = (
                f"{self.config.base_url}{self.config.api_find_novos}"
                f"?page={page_num}&typeVersion=beta&urlListing=%2Fbaza"
            )
            self.log.info("Page {}/{}", page_num, total_pages)
            data = await self.browser.api_request(page_url)
            if isinstance(data, dict):
                count += await self._save_catalog_page(data)
            else:
                self.log.error("Skipping page {}", page_num)
                await self.increment_counter("errors")

        return count

    async def _save_catalog_page(self, page_data: dict[str, Any]) -> int:
        items = page_data.get("data") or []
        if not items:
            return 0

        saved = 0
        for item in items:
            try:
                saved += await self._save_one_complex(item)
            except Exception as exc:
                self.log.error("Failed to save {}: {}", item.get("_id"), exc)
                await self.increment_counter("errors")

        await self.increment_counter("items_parsed", by=len(items))
        return saved

    async def _save_one_complex(self, item: dict[str, Any]) -> int:
        """Save one residential complex as flat rows — one per room count.

        The schema is deliberately denormalised: `image_urls` is duplicated
        across all room-count rows of the same complex. Returns the number
        of rows written.
        """
        name = (item.get("title") or "").strip()
        if not name:
            return 0

        link = item.get("link") or ""
        full_url = f"{self.config.base_url}{link}" if link else None

        locations = item.get("locations") or []
        admin_area = locations[1] if len(locations) > 1 else None
        district = locations[2] if len(locations) > 2 else None

        location_group = _ADMIN_AREA_TO_GROUP.get((admin_area or "").strip()) or (
            locations[0] if locations else None
        )

        developer = item.get("developer") or None

        source_image_urls = self._extract_images(item)
        image_urls: list[str] = []
        if source_image_urls and self.images is not None:
            image_urls = await self.images.download_many(
                source_image_urls,
                referer=f"{self.config.base_url}{link}" if link else self.config.base_url,
            )

        prices = item.get("prices") or []
        if not prices:
            return 0

        inserted = 0
        for p in prices:
            room_name = (p.get("name") or "").strip()
            rooms = _ROOM_MAP.get(room_name)
            if rooms is None:
                continue

            area = safe_float(p.get("area"))
            price = safe_int(p.get("price"))
            if not price or not area:
                continue

            price_per_m2 = round(price / area, 2) if area else None

            await self.db.upsert_listing(
                name=name,
                location_group=location_group,
                admin_area=admin_area,
                district=district,
                developer=developer,
                rooms=rooms,
                area_m2=area,
                price_rub=price,
                price_per_m2=price_per_m2,
                source=self.config.name,
                url=full_url,
                image_urls=image_urls,
            )
            inserted += 1

        return inserted

    def _extract_images(self, item: dict[str, Any]) -> list[str]:
        """Pull image URLs out of `picture`, which varies in shape between records.

        Observed variants: list of `{img: path}` dicts, list of raw strings,
        or a single string. Returns a de-duplicated, order-preserving list.
        """
        raw = item.get("picture")
        if not raw:
            return []

        candidates: list[str] = []
        if isinstance(raw, str):
            candidates.append(raw)
        elif isinstance(raw, list):
            for entry in raw:
                if isinstance(entry, str):
                    candidates.append(entry)
                elif isinstance(entry, dict):
                    img = entry.get("img") or entry.get("url") or entry.get("src")
                    if img:
                        candidates.append(img)

        result: list[str] = []
        seen: set[str] = set()
        for url in candidates:
            absolute = self._absolutize_image(url)
            if absolute and absolute not in seen:
                seen.add(absolute)
                result.append(absolute)
        return result

    def _absolutize_image(self, url: str) -> str | None:
        """Resolve a raw `picture` value to an absolute CDN URL.

        The catalog JSON frequently contains just a hash-like filename; the
        real location is `<filestock>/images/presets/msk/novos/<size>/<hash>.jpg`.
        """
        if not url:
            return None
        url = url.strip()
        if not url:
            return None
        if url.startswith("//"):
            return "https:" + url
        if url.startswith(("http://", "https://")):
            return url
        if url.startswith("/"):
            return f"{self.config.filestock_url}{url}"
        size = self.config.image_preset_size
        return f"{self.config.filestock_url}/images/presets/msk/novos/{size}/{url}"

    async def parse_details(self, limit: int | None = None) -> int:
        self.log.info("Detail parsing is disabled — catalog already carries every field")
        return 0
