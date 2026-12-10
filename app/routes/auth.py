"""Google Sign-In configuration and identity routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.config import settings
from app.dependencies import CurrentUser
from app.schemas import AuthConfigOut, AuthUserOut
from app.services.auth import google_sign_in_enabled

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/config", response_model=AuthConfigOut)
def auth_config() -> AuthConfigOut:
    """Tell the frontend whether Google Sign-In is on and which public client ID to use."""
    enabled = google_sign_in_enabled()
    return AuthConfigOut(
        google_sign_in=enabled,
        google_client_id=settings.GOOGLE_CLIENT_ID.strip() if enabled else None,
    )


@router.get("/me", response_model=AuthUserOut)
def auth_me(user: CurrentUser) -> AuthUserOut:
    """Return the caller's verified Google identity."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Google Sign-In is not enabled on this server.",
        )
    return AuthUserOut(email=user.email, name=user.name, picture=user.picture)
