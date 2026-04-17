from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from dotenv import load_dotenv

import sites  # noqa: F401 — import triggers site registration
from core.database import DatabaseManager
from core.logger import get_logger, setup_logging
from core.minio_storage import MinioStorage
from core.registry import all_sites, get
from core.settings import settings

_env = Path(__file__).parent / ".env"
if _env.exists():
    load_dotenv(_env, override=False)


def _make_storage() -> MinioStorage:
    return MinioStorage(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket=settings.minio_bucket,
        secure=settings.minio_secure,
        public_url=settings.minio_public_url or None,
    )


async def cmd_run(args: argparse.Namespace) -> None:
    db = DatabaseManager(settings.database_url)
    await db.connect()
    await db.init_schema()

    storage = _make_storage()
    await storage.ensure_bucket()

    try:
        entry = get(args.site)
        parser = entry.parser_cls(entry.config, db, storage)
        await parser.run(
            catalog_pages=args.catalog_pages,
            detail_limit=args.detail_limit,
            catalog_only=args.catalog_only,
            details_only=args.details_only,
        )
    finally:
        await db.close()


async def cmd_init_db(_: argparse.Namespace) -> None:
    db = DatabaseManager(settings.database_url)
    await db.connect()
    try:
        await db.init_schema()
    finally:
        await db.close()


def cmd_list(_: argparse.Namespace) -> None:
    log = get_logger("core")
    log.info("Registered sites:")
    for name in all_sites():
        log.info("  - {}", name)


def build_argparser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Multi-site real-estate parser runner")
    p.add_argument("--log-level", default=settings.log_level)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="List registered sites")
    sub.add_parser("init-db", help="Apply schema to the parsers DB")

    pr = sub.add_parser("run", help="Run a parser")
    pr.add_argument("site")
    pr.add_argument("--catalog-pages", type=int, default=None)
    pr.add_argument("--detail-limit", type=int, default=None)
    pr.add_argument("--catalog-only", action="store_true")
    pr.add_argument("--details-only", action="store_true")

    return p


def main() -> None:
    args = build_argparser().parse_args()
    setup_logging(level=args.log_level, log_dir=settings.log_dir)

    if args.cmd == "list":
        cmd_list(args)
    elif args.cmd == "init-db":
        asyncio.run(cmd_init_db(args))
    elif args.cmd == "run":
        asyncio.run(cmd_run(args))


if __name__ == "__main__":
    main()
