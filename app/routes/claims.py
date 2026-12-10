"""Ownership verification claim routes."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.agents.verifier import VerificationError
from app.db import get_db
from app.models import Claim, Item
from app.orchestrator import Orchestrator
from app.schemas import (
    ClaimAnswersIn,
    ClaimAnswersOut,
    ClaimCreateIn,
    ClaimCreateOut,
    HandoffOut,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/claims", tags=["claims"])

_MEDIA_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


@router.post("", response_model=ClaimCreateOut, status_code=status.HTTP_201_CREATED)
def create_claim(
    payload: ClaimCreateIn,
    db: Annotated[Session, Depends(get_db)],
) -> ClaimCreateOut:
    """Initiate an ownership claim on a found item and generate 3 questions."""
    try:
        claim = Orchestrator.on_claim_started(
            db=db,
            found_item_id=payload.found_item_id,
            claimant_name=payload.claimant_name,
            claimant_contact=payload.claimant_contact,
            lost_item_id=payload.lost_item_id,
        )
    except VerificationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    return ClaimCreateOut(
        claim_id=claim.id,
        found_item_id=claim.found_item_id,
        status=claim.status,
        questions=list(claim.questions or []),
    )


@router.post("/{claim_id}/answers", response_model=ClaimAnswersOut)
def submit_claim_answers(
    claim_id: int,
    payload: ClaimAnswersIn,
    db: Annotated[Session, Depends(get_db)],
) -> ClaimAnswersOut:
    """Grade claim verification answers and issue handoff code on approval."""
    try:
        result = Orchestrator.on_answers_submitted(
            db=db,
            claim_id=claim_id,
            answers=payload.answers,
        )
    except VerificationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    handoff_payload = result.get("handoff")
    handoff_out = (
        HandoffOut(
            code=handoff_payload["code"],
            qr_png_base64=handoff_payload["qr_png_base64"],
        )
        if handoff_payload
        else None
    )

    return ClaimAnswersOut(
        claim_id=result["claim_id"],
        status=result["status"],
        score=result["score"],
        reasoning=result["reasoning"],
        attempts_left=result["attempts_left"],
        handoff=handoff_out,
    )


@router.get("/{claim_id}/image")
def get_verified_claim_image(
    claim_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    """Serve the unblurred original item image only after claim approval."""
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Claim not found.",
        )

    if claim.status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Full item image is only available after claim approval.",
        )

    found_item = db.get(Item, claim.found_item_id)
    if found_item is None or not found_item.image_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original item image not found.",
        )

    image_path = Path(found_item.image_path)
    if not image_path.is_file():
        logger.warning(
            "Verified claim_id=%s image missing on disk at %s",
            claim_id,
            image_path,
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original item image file not found.",
        )

    media_type = _MEDIA_TYPES.get(image_path.suffix.lower(), "image/jpeg")
    return FileResponse(path=str(image_path), media_type=media_type)
