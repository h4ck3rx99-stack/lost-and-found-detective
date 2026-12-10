"""Shared FastAPI dependency aliases used by every router.

Declaring them once keeps route signatures short and consistent:
``db: DbSession`` and ``user: CurrentUser``.
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.services.auth import GoogleUser, current_google_user

DbSession = Annotated[Session, Depends(get_db)]
"""A request-scoped SQLAlchemy session."""

CurrentUser = Annotated[GoogleUser | None, Depends(current_google_user)]
"""The verified Google user, or None when Google Sign-In is disabled."""
