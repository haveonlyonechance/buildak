from __future__ import annotations

from dataclasses import dataclass

from core.base_config import BaseSiteConfig


@dataclass
class NovostroyMConfig(BaseSiteConfig):
    name: str = "novostroy-m"
    base_url: str = "https://www.novostroy-m.ru"
    filestock_url: str = "https://filestock-m.ru"

    api_find_novos: str = "/api/novos/get-find-novos"
    api_square_price: str = "/ajax-template/novos-square-price"

    items_per_page: int = 24

    # Available CDN sizes: "120x90", "385x290", "860x450". The largest works
    # both as a thumbnail (scaled down in the UI) and as a full-size card.
    image_preset_size: str = "860x450"


config = NovostroyMConfig()
