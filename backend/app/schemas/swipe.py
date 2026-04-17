from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel

from app.schemas.listing import ListingCard


class SwipeAction(StrEnum):
    LIKE = "like"
    DISLIKE = "dislike"


class SwipeRequest(BaseModel):
    listing_id: int
    action: SwipeAction


class SwipeResponse(BaseModel):
    id: str
    listing_id: int
    action: SwipeAction
    created_at: datetime

    model_config = {"from_attributes": True}


class FavoritesResponse(BaseModel):
    items: list[ListingCard]
    total: int
