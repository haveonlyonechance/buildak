from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

from app.schemas import ListingCard


def _fake_listing(**overrides: object) -> SimpleNamespace:
    base: dict[str, object] = {
        "id": 1,
        "name": "ЖК Тест",
        "rooms": 2,
        "area_m2": Decimal("55.50"),
        "price_rub": 15_000_000,
        "price_per_m2": Decimal("270270.27"),
        "district": "Арбат",
        "admin_area": "ЦАО",
        "developer": "ПИК",
        "image_urls": ["https://cdn.example.com/1.jpg"],
        "url": "https://example.com/1",
    }
    base.update(overrides)
    return SimpleNamespace(**base)


class TestListingCardFromListing:
    def test_converts_decimal_to_float(self) -> None:
        card = ListingCard.from_listing(_fake_listing())  # type: ignore[arg-type]
        assert isinstance(card.area_m2, float)
        assert isinstance(card.price_per_m2, float)
        assert card.area_m2 == 55.5

    def test_none_price_per_m2_preserved(self) -> None:
        card = ListingCard.from_listing(_fake_listing(price_per_m2=None))  # type: ignore[arg-type]
        assert card.price_per_m2 is None

    def test_missing_image_urls_normalised(self) -> None:
        card = ListingCard.from_listing(_fake_listing(image_urls=None))  # type: ignore[arg-type]
        assert card.image_urls == []

    def test_all_fields_copied(self) -> None:
        card = ListingCard.from_listing(_fake_listing())  # type: ignore[arg-type]
        assert card.id == 1
        assert card.name == "ЖК Тест"
        assert card.district == "Арбат"
        assert card.admin_area == "ЦАО"
        assert card.developer == "ПИК"
        assert card.url == "https://example.com/1"
