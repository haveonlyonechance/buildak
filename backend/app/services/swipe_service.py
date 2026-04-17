from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Listing, Swipe
from app.schemas import ListingCard, SwipeAction, SwipeResponse


async def process_swipe(
    user_id: str,
    listing_id: int,
    action: SwipeAction,
    db: AsyncSession,
) -> SwipeResponse:
    """Upsert a swipe keyed on (user_id, listing_id).

    created_at is preserved on repeat swipes; only `action` and updated_at
    (via onupdate) change. Postgres-specific — relies on ON CONFLICT.
    """
    stmt = (
        pg_insert(Swipe)
        .values(user_id=user_id, listing_id=listing_id, action=action.value)
        .on_conflict_do_update(
            index_elements=["user_id", "listing_id"],
            set_={"action": action.value},
        )
        .returning(Swipe.__table__.c.id, Swipe.__table__.c.created_at)
    )
    row = (await db.execute(stmt)).one()
    await db.commit()
    return SwipeResponse(
        id=str(row.id),
        listing_id=listing_id,
        action=action,
        created_at=row.created_at,
    )


async def get_favorites(
    user_id: str,
    db: AsyncSession,
    parsers_db: AsyncSession,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[ListingCard], int]:
    total = (
        await db.scalar(
            select(func.count())
            .select_from(Swipe)
            .where(Swipe.user_id == user_id, Swipe.action == SwipeAction.LIKE.value)
        )
        or 0
    )

    ids_result = await db.execute(
        select(Swipe.listing_id)
        .where(Swipe.user_id == user_id, Swipe.action == SwipeAction.LIKE.value)
        .order_by(Swipe.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    liked_order = [row[0] for row in ids_result.all()]
    if not liked_order:
        return [], total

    listings_result = await parsers_db.execute(select(Listing).where(Listing.id.in_(liked_order)))
    by_id = {listing.id: listing for listing in listings_result.scalars().all()}

    cards = [
        ListingCard.from_listing(listing)
        for listing_id in liked_order
        if (listing := by_id.get(listing_id)) is not None
    ]
    return cards, total
