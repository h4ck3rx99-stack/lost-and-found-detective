"""Platform statistics routes."""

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
    lost_open = (
        db.query(func.count(Item.id))
        .filter(Item.type == "lost", Item.status != "returned")
        .scalar()
        or 0
    )
    found_open = (
        db.query(func.count(Item.id))
        .filter(Item.type == "found", Item.status != "returned")
        .scalar()
        or 0
    )
    matches = db.query(func.count(Match.id)).scalar() or 0

    returned_found = (
        db.query(func.count(Item.id))
        .filter(Item.type == "found", Item.status == "returned")
        .scalar()
        or 0
    )
    returned_lost = (
        db.query(func.count(Item.id))
        .filter(Item.type == "lost", Item.status == "returned")
        .scalar()
        or 0
    )
    returned = max(int(returned_found), int(returned_lost))

    total_lost = (
        db.query(func.count(Item.id))
        .filter(Item.type == "lost")
        .scalar()
        or 0
    )
    avg_score_raw = db.query(func.avg(Match.total_score)).scalar()
    avg_match_score = round(float(avg_score_raw), 4) if avg_score_raw is not None else 0.0
    recovery_rate = (
        round(min(1.0, returned / total_lost), 4) if total_lost > 0 else 0.0
    )

    return StatsOut(
        lost_open=int(lost_open),
        found_open=int(found_open),
        matches=int(matches),
        returned=int(returned),
        avg_match_score=avg_match_score,
        recovery_rate=recovery_rate,
    )
