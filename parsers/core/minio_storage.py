from __future__ import annotations

import asyncio
from io import BytesIO

from minio import Minio
from minio.error import S3Error

from core.logger import get_logger

log = get_logger("minio")


class MinioStorage:
    """Async facade over the synchronous `minio` client.

    Blocking calls are pushed onto a thread so they don't stall the event loop.
    Object keys follow `<source>/<sha1[:2]>/<sha1>.<ext>`; public URLs are
    `<public_url>/<bucket>/<key>`.
    """

    def __init__(
        self,
        *,
        endpoint: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        secure: bool = False,
        public_url: str | None = None,
    ) -> None:
        self._client = Minio(
            endpoint,
            access_key=access_key,
            secret_key=secret_key,
            secure=secure,
        )
        self._bucket = bucket
        if public_url:
            self._public_base = public_url.rstrip("/")
        else:
            scheme = "https" if secure else "http"
            self._public_base = f"{scheme}://{endpoint}"

    async def ensure_bucket(self) -> None:
        def _sync() -> None:
            if not self._client.bucket_exists(self._bucket):
                self._client.make_bucket(self._bucket)
                log.info("Created bucket {!r}", self._bucket)
            else:
                log.debug("Bucket {!r} already exists", self._bucket)

        await asyncio.to_thread(_sync)

    async def exists(self, key: str) -> bool:
        def _sync() -> bool:
            try:
                self._client.stat_object(self._bucket, key)
                return True
            except S3Error:
                return False

        return await asyncio.to_thread(_sync)

    async def put(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        def _sync() -> None:
            self._client.put_object(
                self._bucket,
                key,
                data=BytesIO(data),
                length=len(data),
                content_type=content_type,
            )

        await asyncio.to_thread(_sync)
        return self.public_url(key)

    def public_url(self, key: str) -> str:
        return f"{self._public_base}/{self._bucket}/{key}"
