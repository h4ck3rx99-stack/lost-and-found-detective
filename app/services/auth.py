"""Google Sign-In: server-side verification of Google ID tokens.

When ``GOOGLE_CLIENT_ID`` is configured (production), every write or personal endpoint
(report, claim, answers, full photo, inbox, "my items") requires
``Authorization: Bearer <Google ID token>``. The token is verified against Google's public
keys and the client ID, and the verified email and name are the *only* identity used, so
nobody can act as another person's contact. Browsing stays public.

When no client ID is configured (local development, offline Mock Mode, tests), the
typed name + contact are used so the app still runs end to end without Google.
"""

from __future__ import annotations

import hashlib
import threading
import time
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Header, HTTPException, status

from app.config import settings

_GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})
_TOKEN_CACHE_MAX = 256


@dataclass(frozen=True)
class GoogleUser:
    """Identity extracted from a verified Google ID token."""

    email: str
    name: str
    picture: str
    expires_at: float


_cache: dict[str, GoogleUser] = {}
_cache_lock = threading.Lock()


def google_sign_in_enabled() -> bool:
    """Return True when a Google OAuth client ID is configured."""
    return bool(settings.GOOGLE_CLIENT_ID.strip())


def _fetch_and_verify(token: str) -> dict[str, Any]:
    """Verify signature, audience, and expiry of a Google ID token; return its claims."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    return id_token.verify_oauth2_token(
        token, google_requests.Request(), audience=settings.GOOGLE_CLIENT_ID.strip()
    )


def verify_google_token(token: str) -> GoogleUser:
    """Verify a Google ID token and return the signed-in user.

    Verified tokens are cached by SHA-256 digest until they expire, so Google's
    signing keys are not re-fetched on every request.

    Raises:
        HTTPException: 401 when sign-in is not configured or the token is invalid,
            expired, issued for another client, or has an unverified email.
    """
    if not google_sign_in_enabled():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google Sign-In is not configured on this server.",
        )

    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.time()
    with _cache_lock:
        cached = _cache.get(digest)
        if cached is not None and cached.expires_at > now:
            return cached

    try:
        claims = _fetch_and_verify(token)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google sign-in. Please sign in again.",
        ) from exc

    email = str(claims.get("email", "")).strip().lower()
    if claims.get("iss") not in _GOOGLE_ISSUERS or not email or not claims.get("email_verified"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email is not verified.",
        )

    user = GoogleUser(
        email=email,
        name=str(claims.get("name") or email.split("@")[0])[:120],
        picture=str(claims.get("picture") or ""),
        expires_at=float(claims.get("exp", now + 300)),
    )
    with _cache_lock:
        if len(_cache) >= _TOKEN_CACHE_MAX:
            _cache.clear()
        _cache[digest] = user
    return user


def current_google_user(
    authorization: Annotated[str | None, Header()] = None,
) -> GoogleUser | None:
    """FastAPI dependency: the verified Google user (None only when sign-in is disabled).

    Raises:
        HTTPException: 401 when sign-in is enabled and the request carries no valid token.
    """
    if not authorization:
        if google_sign_in_enabled():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Please sign in with Google to continue.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header must be 'Bearer <Google ID token>'.",
        )
    return verify_google_token(token.strip())


def resolve_identity(
    user: GoogleUser | None, name: str | None, contact: str | None
) -> tuple[str, str]:
    """Return the (name, contact) to act as: the verified Google identity when signed in,
    otherwise (sign-in disabled) the typed values.

    Raises:
        HTTPException: 400 when sign-in is disabled and name or contact is missing.
    """
    if user is not None:
        return user.name, user.email
    clean_name = (name or "").strip()
    clean_contact = (contact or "").strip()
    if not clean_name or not clean_contact:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Name and contact are required.",
        )
    return clean_name, clean_contact


def clear_token_cache() -> None:
    """Drop all cached verified tokens (used by tests)."""
    with _cache_lock:
        _cache.clear()
