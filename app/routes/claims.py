"""Ownership verification claim routes with rate limiting and Pydantic validation."""

from __future__ import annotations

import logging
from pathlib import Path as FsPath
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request, status
from fastapi.responses import FileResponse
from pydantic import Field, field_validator
from sqlalchemy.orm import Session, selectinload

from app.agents.verifier import VerificationError
from app.db import get_db
from app.models import Claim
from app.orchestrator import Orchestrator
from app.schemas import (
    ClaimAnswersIn,
    ClaimAnswersOut,
    ClaimCreateIn,
    ClaimCreateOut,
    HandoffOut,
)
from app.services.auth import GoogleUser, current_google_user, resolve_identity
from app.services.events import enforce_rate_limit

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/claims", tags=["claims"])

_MEDIA_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

_ANSWER_RATE_LIMIT_PER_CLAIM = 10
_ANSWER_RATE_LIMIT_PER_IP = 40
_RATE_WINDOW_SECONDS = 60.0


class ValidatedClaimCreateIn(ClaimCreateIn):
    """Strict input validation for initiating a claim."""

    found_item_id: int = Field(ge=1)
    lost_item_id: int | None = Field(default=None, ge=1)

    @field_validator("claimant_name", "claimant_contact")
    @classmethod
    def _strip_non_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned


class ValidatedClaimAnswersIn(ClaimAnswersIn):
    """Strict input validation for claim answer submissions."""

    @field_validator("answers")
    @classmethod
    def _validate_answers(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for entry in values:
            text = entry.strip()
            if len(text) > 1000:
                raise ValueError("Each answer must be 1000 characters or fewer.")
            cleaned.append(text)
        return cleaned


def _require_claim_owner(db: Session, claim_id: int, user: GoogleUser | None) -> None:
    """When signed in with Google, only the claimant may act on their claim (403 otherwise)."""
    if user is None:
        return
    claim = db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found.")
    if (claim.claimant_contact or "").strip().lower() != user.email:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This claim belongs to a different account.",
        )


def _extract_client_ip(request: Request) -> str:
    """Resolve client IP from X-Forwarded-For or socket peer address."""
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


@router.post("", response_model=ClaimCreateOut, status_code=status.HTTP_201_CREATED)
def create_claim(
    payload: ValidatedClaimCreateIn,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[GoogleUser | None, Depends(current_google_user)],
) -> ClaimCreateOut:
    """Initiate an ownership claim on a found item and generate 3 questions."""
    claimant_name, claimant_contact = resolve_identity(
        user, payload.claimant_name, payload.claimant_contact
    )
    try:
        claim = Orchestrator.on_claim_started(
            db=db,
            found_item_id=payload.found_item_id,
            claimant_name=claimant_name,
            claimant_contact=claimant_contact,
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
    claim_id: Annotated[int, Path(ge=1)],
    payload: ValidatedClaimAnswersIn,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[GoogleUser | None, Depends(current_google_user)],
) -> ClaimAnswersOut:
    """Grade claim verification answers and issue handoff code on approval."""
    _require_claim_owner(db, claim_id, user)
    client_ip = _extract_client_ip(request)
    for key, limit in (
        (f"answers:claim:{claim_id}", _ANSWER_RATE_LIMIT_PER_CLAIM),
        (f"answers:ip:{client_ip}", _ANSWER_RATE_LIMIT_PER_IP),
    ):
        retry_after = enforce_rate_limit(
            key,
            limit=limit,
            window_seconds=_RATE_WINDOW_SECONDS,
            agent="VerifierAgent",
            action="answers_rate_limited",
            claim_id=claim_id,
        )
        if retry_after is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many verification attempts. Please try again shortly.",
                headers={"Retry-After": str(retry_after)},
            )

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
    claim_id: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[GoogleUser | None, Depends(current_google_user)],
) -> FileResponse:
    """Serve the unblurred original item image only after claim approval."""
    _require_claim_owner(db, claim_id, user)
    claim = (
        db.query(Claim)
        .options(selectinload(Claim.found_item))
        .filter(Claim.id == claim_id)
        .one_or_none()
    )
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

    found_item = claim.found_item
    if found_item is None or not found_item.image_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original item image not found.",
        )

    image_path = FsPath(found_item.image_path)
    if not image_path.is_file():
        logger.warning(
            "verified_claim_image_missing",
            extra={
                "agent": "VerifierAgent",
                "action": "image_missing",
                "item_id": found_item.id,
                "claim_id": claim_id,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original item image file not found.",
        )

    media_type = _MEDIA_TYPES.get(image_path.suffix.lower(), "image/jpeg")
    return FileResponse(path=str(image_path), media_type=media_type)
