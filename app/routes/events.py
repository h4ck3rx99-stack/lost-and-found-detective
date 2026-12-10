"""Agent activity timeline routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import AgentEvent
from app.schemas import AgentEventOut

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", response_model=list[AgentEventOut])
def list_events(
    db: Annotated[Session, Depends(get_db)],
    item_id: Annotated[int | None, Query(ge=1)] = None,
    claim_id: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AgentEventOut]:
    """List agent events optionally filtered by item or claim, newest first."""
    query = db.query(AgentEvent)
    if item_id is not None:
        query = query.filter(AgentEvent.item_id == item_id)
    if claim_id is not None:
        query = query.filter(AgentEvent.claim_id == claim_id)

    rows = (
        query.order_by(AgentEvent.created_at.desc(), AgentEvent.id.desc())
        .limit(limit)
        .all()
    )
    return [AgentEventOut.model_validate(row) for row in rows]


@router.get("/recent", response_model=list[AgentEventOut])
def list_recent_events(
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AgentEventOut]:
    """List the most recent agent events across the platform."""
    rows = (
        db.query(AgentEvent)
        .order_by(AgentEvent.created_at.desc(), AgentEvent.id.desc())
        .limit(limit)
        .all()
    )
    return [AgentEventOut.model_validate(row) for row in rows]
