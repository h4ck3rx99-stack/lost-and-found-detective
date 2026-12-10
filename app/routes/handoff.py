"""Security desk handoff verification routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.agents.handoff import HandoffError
from app.db import get_db
from app.orchestrator import Orchestrator
from app.schemas import HandoffVerifyIn, HandoffVerifyOut, ItemPublic

router = APIRouter(prefix="/api/handoff", tags=["handoff"])


@router.post("/verify", response_model=HandoffVerifyOut)
def verify_handoff(
    payload: HandoffVerifyIn,
    db: Annotated[Session, Depends(get_db)],
) -> HandoffVerifyOut:
    """Redeem a handoff code and mark item recovery complete."""
    try:
        result = Orchestrator.on_handoff_verified(db=db, code=payload.code)
    except HandoffError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    return HandoffVerifyOut(
        ok=bool(result["ok"]),
        item=ItemPublic.model_validate(result["item"]),
        message=str(result["message"]),
    )
