"""Platform statistics routes using aggregated SQL queries."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Item, Match
from app.schemas import StatsOut

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/stats", response_model=StatsOut)
def get_stats(db: Annotated[Session, Depends(get_db)]) -> StatsOut:
    """Return aggregate lost/found, match, and recovery statistics."""
    grouped_counts = (
        db.query(Item.type, Item.status, func.count(Item.id))
        .group_by(Item.type, Item.status)
        .all()
    )

    lost_open = 0
    found_open = 0
    returned_found = 0
    returned_lost = 0
    total_lost = 0

    for item_type, item_status, count in grouped_counts:
        qty = int(count)
        if item_type == "lost":
            total_lost += qty
            if item_status == "returned":
                returned_lost += qty
            else:
                lost_open += qty
        elif item_type == "found":
            if item_status == "returned":
                returned_found += qty
            else:
                found_open += qty

    returned = max(returned_found, returned_lost)

    match_count_raw, avg_score_raw = db.query(
        func.count(Match.id),
        func.avg(Match.total_score),
    ).one()
    matches = int(match_count_raw or 0)
    avg_match_score = round(float(avg_score_raw), 4) if avg_score_raw is not None else 0.0
    recovery_rate = (
        round(min(1.0, returned / total_lost), 4) if total_lost > 0 else 0.0
    )

    return StatsOut(
        lost_open=lost_open,
        found_open=found_open,
        matches=matches,
        returned=returned,
        avg_match_score=avg_match_score,
        recovery_rate=recovery_rate,
    )
