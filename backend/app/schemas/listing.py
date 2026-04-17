from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel

if TYPE_CHECKING:
    from app.models import Listing


class ListingResponse(BaseModel):
    id: int
    name: str
    location_group: str | None = None
    admin_area: str | None = None
    district: str | None = None
    developer: str | None = None
    rooms: int
    area_m2: float
    price_rub: int
    price_per_m2: float | None = None
    source: str
    url: str | None = None
    image_urls: list[str] = []
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ListingCard(BaseModel):
    """Compact listing view used in the swipe feed and favorites."""

    id: int
    name: str
    rooms: int
    area_m2: float
    price_rub: int
    price_per_m2: float | None = None
    district: str | None = None
    admin_area: str | None = None
    developer: str | None = None
    image_urls: list[str] = []
    url: str | None = None

    model_config = {"from_attributes": True}

    @classmethod
    def from_listing(cls, listing: Listing) -> ListingCard:
        return cls(
            id=listing.id,
            name=listing.name,
            rooms=listing.rooms,
            area_m2=float(listing.area_m2),
            price_rub=listing.price_rub,
            price_per_m2=(
                float(listing.price_per_m2) if listing.price_per_m2 is not None else None
            ),
            district=listing.district,
            admin_area=listing.admin_area,
            developer=listing.developer,
            image_urls=list(listing.image_urls or []),
            url=listing.url,
        )
