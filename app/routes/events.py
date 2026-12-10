"""Agent activity timeline routes (stubbed for Agent B)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import AgentEventOut

router = APIRouter(prefix="/api/events", tags=["events"])


@router.get("", response_model=list[AgentEventOut])
def list_events(
    item_id: int | None = Query(None),
    claim_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[AgentEventOut]:
    """List agent events optionally filtered by item or claim."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )


@router.get("/recent", response_model=list[AgentEventOut])
def list_recent_events(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[AgentEventOut]:
    """List the most recent agent events across the platform."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )
