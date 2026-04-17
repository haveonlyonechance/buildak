from __future__ import annotations

from core.registry import register

from .config import config
from .parser import NovostroyMParser

register(config.name, NovostroyMParser, config)
