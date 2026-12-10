"""Security desk handoff verification routes (stubbed for Agent B)."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import HandoffVerifyIn, HandoffVerifyOut

router = APIRouter(prefix="/api/handoff", tags=["handoff"])


@router.post("/verify", response_model=HandoffVerifyOut)
def verify_handoff(
    payload: HandoffVerifyIn,
    db: Session = Depends(get_db),
) -> HandoffVerifyOut:
    """Redeem a handoff code and mark item recovery complete."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )
