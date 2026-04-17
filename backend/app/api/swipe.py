from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db, get_parsers_db
from app.core.security import get_current_user_id
from app.schemas import FavoritesResponse, SwipeRequest, SwipeResponse
from app.services.swipe_service import get_favorites, process_swipe

router = APIRouter(prefix="/api", tags=["swipe"])


@router.post("/swipe", response_model=SwipeResponse)
async def swipe(
    body: SwipeRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> SwipeResponse:
    return await process_swipe(user_id, body.listing_id, body.action, db)


@router.get("/favorites", response_model=FavoritesResponse)
async def favorites(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
    parsers_db: AsyncSession = Depends(get_parsers_db),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> FavoritesResponse:
    items, total = await get_favorites(user_id, db, parsers_db, limit=limit, offset=offset)
    return FavoritesResponse(items=items, total=total)
