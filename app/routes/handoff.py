"""Security desk handoff verification routes with IP rate limiting."""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import field_validator
from sqlalchemy.orm import Session

from app.agents.handoff import HandoffError
from app.db import get_db
from app.orchestrator import Orchestrator
from app.schemas import HandoffVerifyIn, HandoffVerifyOut, ItemPublic
from app.services.events import enforce_rate_limit

router = APIRouter(prefix="/api/handoff", tags=["handoff"])

_HANDOFF_CODE_RE = re.compile(r"^[A-Za-z0-9-]+$")
_HANDOFF_RATE_LIMIT_PER_IP = 25
_RATE_WINDOW_SECONDS = 60.0


class ValidatedHandoffVerifyIn(HandoffVerifyIn):
    """Strict input validation for handoff verification codes."""

    @field_validator("code")
    @classmethod
    def _validate_code(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not cleaned or not _HANDOFF_CODE_RE.fullmatch(cleaned):
            raise ValueError("Handoff code must be alphanumeric.")
        return cleaned


def _extract_client_ip(request: Request) -> str:
    """Resolve client IP from X-Forwarded-For or socket peer address."""
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


@router.post("/verify", response_model=HandoffVerifyOut)
def verify_handoff(
    payload: ValidatedHandoffVerifyIn,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> HandoffVerifyOut:
    """Redeem a handoff code and mark item recovery complete."""
    client_ip = _extract_client_ip(request)
    retry_after = enforce_rate_limit(
        f"handoff:ip:{client_ip}",
        limit=_HANDOFF_RATE_LIMIT_PER_IP,
        window_seconds=_RATE_WINDOW_SECONDS,
        agent="HandoffAgent",
        action="verify_rate_limited",
    )
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many handoff verification requests. Please try again shortly.",
            headers={"Retry-After": str(retry_after)},
        )

    try:
        result = Orchestrator.on_handoff_verified(db=db, code=payload.code)
    except HandoffError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    return HandoffVerifyOut(
        ok=bool(result["ok"]),
        item=ItemPublic.model_validate(result["item"]),
        message=str(result["message"]),
    )
