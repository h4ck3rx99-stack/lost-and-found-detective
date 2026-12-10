"""Notification routes for retrieving and acknowledging user alerts."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Notification
from app.schemas import NotificationOut, OkOut

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    contact: Annotated[str, Query(min_length=1, max_length=120, pattern=r".*\S.*")],
    db: Annotated[Session, Depends(get_db)],
) -> list[NotificationOut]:
    """List notifications for a specific contact identifier, newest first."""
    clean_contact = contact.strip().lower()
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
) -> OkOut:
    """Mark a notification as read."""
    notification = db.get(Notification, notification_id)
    if notification is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found.",
        )

    notification.read = True
    db.commit()
    return OkOut(ok=True)
