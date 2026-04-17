from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ParserSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    log_level: str = "INFO"
    log_dir: str = "logs"
    browser_headless: bool = False
    browser_no_sandbox: bool = False

    database_url: str = "postgresql://postgres:postgres@localhost:5432/real_estate"

    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"  # noqa: S105 MinIO's documented dev default
    minio_bucket: str = "real-estate"
    minio_secure: bool = False
    minio_public_url: str = Field(default="")


settings = ParserSettings()
