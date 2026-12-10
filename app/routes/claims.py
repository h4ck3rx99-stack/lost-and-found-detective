"""Ownership verification claim routes (stubbed for Agent B)."""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import ClaimAnswersIn, ClaimAnswersOut, ClaimCreateIn, ClaimCreateOut

router = APIRouter(prefix="/api/claims", tags=["claims"])


@router.post("", response_model=ClaimCreateOut, status_code=status.HTTP_201_CREATED)
def create_claim(
    payload: ClaimCreateIn,
    db: Session = Depends(get_db),
) -> ClaimCreateOut:
    """Initiate an ownership claim on a found item and generate 3 questions."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )


@router.post("/{claim_id}/answers", response_model=ClaimAnswersOut)
def submit_claim_answers(
    claim_id: int,
    payload: ClaimAnswersIn,
    db: Session = Depends(get_db),
) -> ClaimAnswersOut:
    """Grade claim verification answers and issue handoff code on approval."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )


@router.get("/{claim_id}/image")
def get_verified_claim_image(
    claim_id: int,
    db: Session = Depends(get_db),
) -> Response:
    """Serve the unblurred original item image only after claim approval."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )
