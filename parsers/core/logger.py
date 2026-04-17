from __future__ import annotations

import logging
import sys
from pathlib import Path
from types import FrameType
from typing import Any

from loguru import logger

_configured = False
_log_dir = Path("logs")
_site_sinks: set[str] = set()

_CONSOLE_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss}</green> "
    "<level>{level: <8}</level> "
    "<cyan>{extra[site]: <14}</cyan> "
    "<magenta>{name}:{function}:{line}</magenta> "
    "<level>{message}</level>"
)

_FILE_FORMAT = (
    "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level: <8} | "
    "{extra[site]: <14} | {name}:{function}:{line} | {message}"
)


class _InterceptHandler(logging.Handler):
    """Route records from the stdlib `logging` module into loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level: str | int = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        frame: FrameType | None
        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(level, record.getMessage())


def setup_logging(
    level: str = "INFO",
    log_dir: str | Path = "logs",
    intercept_stdlib: bool = True,
) -> None:
    """Configure loguru sinks. Idempotent; subsequent calls are no-ops."""
    global _configured, _log_dir
    if _configured:
        return

    _log_dir = Path(log_dir)
    _log_dir.mkdir(parents=True, exist_ok=True)

    logger.remove()
    logger.configure(extra={"site": "core"})

    logger.add(
        sys.stdout,
        level=level,
        format=_CONSOLE_FORMAT,
        colorize=True,
        backtrace=True,
        diagnose=False,
        enqueue=True,
    )

    logger.add(
        _log_dir / "all.log",
        level=level,
        format=_FILE_FORMAT,
        rotation="50 MB",
        retention="14 days",
        compression="zip",
        encoding="utf-8",
        enqueue=True,
    )

    logger.add(
        _log_dir / "errors.log",
        level="ERROR",
        format=_FILE_FORMAT,
        rotation="20 MB",
        retention="30 days",
        compression="zip",
        encoding="utf-8",
        enqueue=True,
        backtrace=True,
        diagnose=False,
    )

    if intercept_stdlib:
        logging.basicConfig(handlers=[_InterceptHandler()], level=0, force=True)
        for noisy in ("asyncio", "sqlalchemy.engine.Engine", "playwright"):
            logging.getLogger(noisy).setLevel(logging.WARNING)

    _configured = True


def get_logger(site: str = "core") -> Any:
    if not _configured:
        setup_logging()
    _ensure_site_sink(site)
    return logger.bind(site=site)


def _ensure_site_sink(site: str) -> None:
    """Attach a per-site daily file sink on first use. Idempotent per site."""
    if site in _site_sinks or site == "core":
        return

    site_dir = _log_dir / site
    site_dir.mkdir(parents=True, exist_ok=True)

    def _matches_site(record: Any) -> bool:
        return bool(record["extra"].get("site") == site)

    logger.add(
        site_dir / "{time:YYYY-MM-DD}.log",
        level="DEBUG",
        format=_FILE_FORMAT,
        rotation="00:00",
        retention="30 days",
        compression="zip",
        encoding="utf-8",
        enqueue=True,
        filter=_matches_site,
    )
    _site_sinks.add(site)
