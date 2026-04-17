from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_parsers_db
from app.models import Listing
from app.schemas import ListingResponse

router = APIRouter(prefix="/api", tags=["listings"])


@router.get("/listings/{listing_id}", response_model=ListingResponse)
async def get_listing(
    listing_id: int,
    parsers_db: AsyncSession = Depends(get_parsers_db),
) -> ListingResponse:
    listing = await parsers_db.get(Listing, listing_id)
    if listing is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Listing not found")
    return ListingResponse.model_validate(listing)
