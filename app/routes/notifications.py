"""Notification routes (stubbed for Agent B)."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import NotificationOut, OkOut

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    contact: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> list[NotificationOut]:
    """List notifications for a specific contact identifier."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )


@router.post("/{notification_id}/read", response_model=OkOut)
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
) -> OkOut:
    """Mark a notification as read."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )
