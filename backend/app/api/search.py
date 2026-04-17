from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db, get_parsers_db
from app.core.security import get_current_user_id
from app.schemas import SearchRequest, SearchResponse
from app.services.search_service import search_listings

router = APIRouter(prefix="/api", tags=["search"])


@router.post("/search", response_model=SearchResponse)
async def search(
    body: SearchRequest,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
    parsers_db: AsyncSession = Depends(get_parsers_db),
) -> SearchResponse:
    return await search_listings(body, user_id, db, parsers_db)
