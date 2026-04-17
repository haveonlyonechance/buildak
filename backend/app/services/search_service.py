from __future__ import annotations

from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnExpressionArgument

from app.core.logger import get_logger
from app.models import Listing, Search
from app.schemas import (
    ListingCard,
    ParsedSearchParams,
    SearchRequest,
    SearchResponse,
    SortOrder,
)
from app.services.ai_service import parse_prompt

log = get_logger(__name__)

_SORT_MAP: dict[SortOrder, ColumnElement] = {
    SortOrder.PRICE_ASC: Listing.price_rub.asc(),
    SortOrder.PRICE_DESC: Listing.price_rub.desc(),
    SortOrder.AREA_ASC: Listing.area_m2.asc(),
    SortOrder.AREA_DESC: Listing.area_m2.desc(),
}
_DEFAULT_SORT = Listing.price_rub.asc()


async def search_listings(
    request: SearchRequest,
    user_id: str,
    db: AsyncSession,
    parsers_db: AsyncSession,
) -> SearchResponse:
    params = await parse_prompt(request.prompt)
    log.info("prompt={!r} parsed={}", request.prompt, params.model_dump(exclude_none=True))

    conditions = build_filters(params)
    order_by = _SORT_MAP.get(params.sort_by, _DEFAULT_SORT) if params.sort_by else _DEFAULT_SORT
    cards, total = await _fetch_listings(
        parsers_db,
        conditions=conditions,
        order_by=order_by,
        limit=request.limit,
        offset=request.offset,
    )
    search_id = await _save_search_history(db, user_id, request.prompt, params, total)

    return SearchResponse(
        search_id=search_id,
        parsed_params=params,
        results=cards,
        total=total,
    )


async def _fetch_listings(
    parsers_db: AsyncSession,
    *,
    conditions: list[ColumnExpressionArgument[bool]],
    order_by: ColumnElement,
    limit: int,
    offset: int,
) -> tuple[list[ListingCard], int]:
    stmt = select(Listing)
    if conditions:
        stmt = stmt.where(and_(*conditions))
    stmt = stmt.order_by(order_by).limit(limit).offset(offset)

    result = await parsers_db.execute(stmt)
    cards = [ListingCard.from_listing(listing) for listing in result.scalars().all()]

    count_stmt = select(func.count()).select_from(Listing)
    if conditions:
        count_stmt = count_stmt.where(and_(*conditions))
    total = await parsers_db.scalar(count_stmt) or 0
    return cards, total


async def _save_search_history(
    db: AsyncSession,
    user_id: str,
    prompt: str,
    params: ParsedSearchParams,
    total: int,
) -> str:
    record = Search(
        user_id=user_id,
        prompt=prompt,
        parsed_params=params.model_dump(mode="json"),
        results_count=total,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record.id


def build_filters(params: ParsedSearchParams) -> list[ColumnExpressionArgument[bool]]:
    conditions: list[ColumnExpressionArgument[bool]] = []
    conditions.extend(_room_conditions(params))
    conditions.extend(_range_conditions(params))
    conditions.extend(_location_conditions(params))

    if params.developer:
        conditions.append(Listing.developer.ilike(f"%{params.developer}%"))

    return conditions


def _room_conditions(params: ParsedSearchParams) -> list[ColumnExpressionArgument[bool]]:
    if params.rooms is not None:
        return [Listing.rooms == params.rooms]
    bounds: list[ColumnExpressionArgument[bool]] = []
    if params.min_rooms is not None:
        bounds.append(Listing.rooms >= params.min_rooms)
    if params.max_rooms is not None:
        bounds.append(Listing.rooms <= params.max_rooms)
    return bounds


def _range_conditions(params: ParsedSearchParams) -> list[ColumnExpressionArgument[bool]]:
    conditions: list[ColumnExpressionArgument[bool]] = []
    if params.min_price is not None:
        conditions.append(Listing.price_rub >= params.min_price)
    if params.max_price is not None:
        conditions.append(Listing.price_rub <= params.max_price)
    if params.min_area is not None:
        conditions.append(Listing.area_m2 >= params.min_area)
    if params.max_area is not None:
        conditions.append(Listing.area_m2 <= params.max_area)
    return conditions


def _location_conditions(params: ParsedSearchParams) -> list[ColumnExpressionArgument[bool]]:
    conditions: list[ColumnExpressionArgument[bool]] = []
    if params.districts:
        conditions.append(or_(*[Listing.district.ilike(f"%{d}%") for d in params.districts]))
    if params.admin_areas:
        conditions.append(or_(*[Listing.admin_area.ilike(f"%{a}%") for a in params.admin_areas]))
    return conditions
