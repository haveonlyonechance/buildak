from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from app.schemas.listing import ListingCard


class SortOrder(StrEnum):
    PRICE_ASC = "price_asc"
    PRICE_DESC = "price_desc"
    AREA_ASC = "area_asc"
    AREA_DESC = "area_desc"


class SearchRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=1000)
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class ParsedSearchParams(BaseModel):
    """Structured parameters extracted by the LLM from a free-text query."""

    rooms: int | None = Field(default=None, ge=0, le=20)
    min_rooms: int | None = Field(default=None, ge=0, le=20)
    max_rooms: int | None = Field(default=None, ge=0, le=20)
    min_price: int | None = Field(default=None, ge=0)
    max_price: int | None = Field(default=None, ge=0)
    min_area: float | None = Field(default=None, ge=0)
    max_area: float | None = Field(default=None, ge=0)
    districts: list[str] = Field(default_factory=list)
    admin_areas: list[str] = Field(default_factory=list)
    developer: str | None = None
    sort_by: SortOrder | None = None


class SearchResponse(BaseModel):
    search_id: str
    parsed_params: ParsedSearchParams
    results: list[ListingCard]
    total: int
