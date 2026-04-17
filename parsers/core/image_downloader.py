from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path
from urllib.parse import urlparse

from patchright.async_api import BrowserContext

from core.logger import get_logger
from core.minio_storage import MinioStorage

_EXT_FALLBACK = ".jpg"
_ALLOWED_EXT: frozenset[str] = frozenset({".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"})

_EXT_TO_CT: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".avif": "image/avif",
}


class ImageDownloader:
    """Download images via the browser context and upload them to MinIO.

    The browser path preserves cookies, Referer, and anti-bot state that a
    plain HTTP client would lose. Keys are deterministic from the URL, so
    re-runs short-circuit on `MinioStorage.exists`.
    """

    def __init__(
        self,
        context: BrowserContext,
        storage: MinioStorage,
        *,
        source: str,
    ) -> None:
        self.context = context
        self.storage = storage
        self.source = source
        self.log = get_logger(source)

    async def download_many(self, urls: list[str], *, referer: str | None = None) -> list[str]:
        result: list[str] = []
        for url in urls:
            public = await self.download_one(url, referer=referer)
            if public:
                result.append(public)
        return result

    async def download_one(self, url: str, *, referer: str | None = None) -> str | None:
        if not url:
            return None

        ext = self._guess_ext(url)
        digest = hashlib.sha1(url.encode("utf-8"), usedforsecurity=False).hexdigest()
        subdir = digest[:2]
        key = f"{self.source}/{subdir}/{digest}{ext}"

        if await self.storage.exists(key):
            return self.storage.public_url(key)

        try:
            headers: dict[str, str] = {}
            if referer:
                headers["Referer"] = referer

            resp = await self.context.request.get(url, headers=headers)

            if not resp.ok:
                self.log.warning("Image {} returned HTTP {}", url, resp.status)
                return None

            body = await resp.body()
            if not body:
                self.log.warning("Image {} came back empty", url)
                return None

            ct_ext = _ext_from_content_type(resp.headers.get("content-type", ""))
            if ct_ext and ct_ext != ext:
                ext = ct_ext
                key = f"{self.source}/{subdir}/{digest}{ext}"

            content_type = _EXT_TO_CT.get(ext, "application/octet-stream")
            public_url = await self.storage.put(key, body, content_type)

            self.log.debug("Uploaded {} ({} bytes) to {}", url, len(body), key)
            return public_url

        except Exception as exc:
            self.log.warning("Download failed for {}: {}", url, exc)
            return None

    @staticmethod
    def _guess_ext(url: str) -> str:
        suffix = Path(urlparse(url).path).suffix.lower()
        return suffix if suffix in _ALLOWED_EXT else _EXT_FALLBACK


def _ext_from_content_type(ct: str) -> str | None:
    ct = (ct or "").split(";")[0].strip().lower()
    if not ct:
        return None
    ext = mimetypes.guess_extension(ct)
    if ext == ".jpe":
        ext = ".jpg"
    if ext and ext in _ALLOWED_EXT:
        return ext
    return None
