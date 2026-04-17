from __future__ import annotations

from dataclasses import dataclass

from core.base_config import BaseSiteConfig
from core.base_parser import BaseParser


@dataclass(frozen=True)
class SiteEntry:
    name: str
    parser_cls: type[BaseParser]
    config: BaseSiteConfig


_registry: dict[str, SiteEntry] = {}


def register(
    name: str,
    parser_cls: type[BaseParser],
    config: BaseSiteConfig,
) -> None:
    if name in _registry:
        raise ValueError(f"Site {name!r} is already registered")
    _registry[name] = SiteEntry(name=name, parser_cls=parser_cls, config=config)


def get(name: str) -> SiteEntry:
    if name not in _registry:
        known = ", ".join(_registry) or "<empty>"
        raise KeyError(f"Unknown site {name!r}. Registered: {known}")
    return _registry[name]


def all_sites() -> list[str]:
    return sorted(_registry)
