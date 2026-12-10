"""Notification routes for retrieving and acknowledging user alerts."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Notification
from app.schemas import NotificationOut, OkOut
from app.services.auth import GoogleUser, current_google_user

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[GoogleUser | None, Depends(current_google_user)],
    contact: Annotated[str | None, Query(max_length=120)] = None,
) -> list[NotificationOut]:
    """List the caller's notifications, newest first.

    Signed-in callers always get their own Google email's inbox; `contact` is only
    used when Google Sign-In is disabled.
    """
    clean_contact = user.email if user is not None else (contact or "").strip().lower()
    if not clean_contact:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="contact query parameter must not be empty.",
        )

    rows = (
        db.query(Notification)
        .filter(func.lower(Notification.recipient_contact) == clean_contact)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .all()
    )
    return [NotificationOut.model_validate(row) for row in rows]


@router.post("/{notification_id}/read", response_model=OkOut)
def mark_notification_read(
    notification_id: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
    user: Annotated[GoogleUser | None, Depends(current_google_user)],
) -> OkOut:
    """Mark one of the caller's notifications as read."""
    notification = db.get(Notification, notification_id)
    if notification is None or (
        user is not None and notification.recipient_contact.strip().lower() != user.email
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )

    notification.read = True
    db.commit()
    return OkOut(ok=True)
