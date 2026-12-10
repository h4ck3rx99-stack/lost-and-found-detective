"""Tests for required Google Sign-In and the mandatory item photo.

Google's token verification is stubbed so the tests stay offline and deterministic;
everything else (dependency wiring, identity override, ownership checks) is real.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from tests.conftest import make_test_image_bytes

CLIENT_ID = "test-client.apps.googleusercontent.com"
TOKENS: dict[str, dict[str, Any]] = {
    "token-asha": {
        "iss": "https://accounts.google.com",
        "email": "asha@svyasa.edu.in",
        "email_verified": True,
        "name": "Asha Rao",
        "exp": 4_102_444_800,
    },
    "token-vikram": {
        "iss": "accounts.google.com",
        "email": "vikram@svyasa.edu.in",
        "email_verified": True,
        "name": "Vikram S",
        "exp": 4_102_444_800,
    },
    "token-unverified": {
        "iss": "accounts.google.com",
        "email": "ghost@example.com",
        "email_verified": False,
        "exp": 4_102_444_800,
    },
}


@pytest.fixture()
def google_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Enable Google Sign-In with a stubbed token verifier."""
    from app.services import auth

    def _fake_verify(token: str) -> dict[str, Any]:
        if token not in TOKENS:
            raise ValueError("bad token")
        return TOKENS[token]

    monkeypatch.setattr(auth.settings, "GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setattr(auth, "_fetch_and_verify", _fake_verify)
    auth.clear_token_cache()


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _report(
    client: Any, item_type: str, headers: dict[str, str] | None = None, **extra: str
) -> Any:
    data = {
        "type": item_type,
        "title": "Black Earbuds Case",
        "description": "Black wireless earbuds charging case",
        "location_name": "Library",
        "occurred_at": datetime(2026, 12, 10, 10, 0, tzinfo=UTC).isoformat(),
        **extra,
    }
    return client.post(
        "/api/items",
        data=data,
        files={"image": ("item.jpg", make_test_image_bytes(), "image/jpeg")},
        headers=headers or {},
    )


def test_photo_is_required(client: Any) -> None:
    """Reporting without a photo is rejected."""
    resp = client.post(
        "/api/items",
        data={
            "type": "lost",
            "title": "Umbrella",
            "description": "Blue umbrella",
            "location_name": "Library",
            "occurred_at": "2026-12-10T10:00:00+00:00",
            "reporter_name": "A",
            "reporter_contact": "a@svyasa.edu.in",
        },
    )
    assert resp.status_code == 422


def test_auth_config_reports_disabled_by_default(client: Any) -> None:
    """Without a client ID the frontend is told sign-in is off."""
    body = client.get("/api/auth/config").json()
    assert body == {"google_sign_in": False, "google_client_id": None}


def test_sign_in_required_for_personal_actions(client: Any, google_on: None) -> None:
    """With sign-in on, writes and personal reads need a token; browsing stays public."""
    assert client.get("/api/auth/config").json()["google_client_id"] == CLIENT_ID
    assert _report(client, "lost", reporter_name="X", reporter_contact="x@y.z").status_code == 401
    assert client.get("/api/notifications?contact=asha@svyasa.edu.in").status_code == 401
    assert client.get("/api/my/items?contact=asha@svyasa.edu.in").status_code == 401
    assert client.post("/api/claims", json={"found_item_id": 1}).status_code == 401
    assert client.get("/api/items").status_code == 200
    assert client.get("/api/stats").status_code == 200


def test_invalid_or_unverified_tokens_rejected(client: Any, google_on: None) -> None:
    """Forged, malformed, or unverified-email tokens get 401."""
    assert client.get("/api/auth/me", headers=_bearer("forged")).status_code == 401
    assert client.get("/api/auth/me", headers=_bearer("token-unverified")).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Basic abc"}).status_code == 401
    me = client.get("/api/auth/me", headers=_bearer("token-asha"))
    assert me.status_code == 200
    assert me.json()["email"] == "asha@svyasa.edu.in"


def test_google_identity_overrides_typed_contact(
    client: Any, db_session: Any, google_on: None
) -> None:
    """A signed-in reporter cannot claim to be someone else via form fields."""
    from app.models import Item

    resp = _report(
        client,
        "lost",
        headers=_bearer("token-asha"),
        reporter_name="Impostor",
        reporter_contact="vikram@svyasa.edu.in",
    )
    assert resp.status_code == 201, resp.text
    item = db_session.get(Item, resp.json()["item"]["id"])
    assert item.reporter_contact == "asha@svyasa.edu.in"
    assert item.reporter_name == "Asha Rao"

    mine = client.get("/api/my/items?contact=vikram@svyasa.edu.in", headers=_bearer("token-asha"))
    assert [i["id"] for i in mine.json()] == [item.id]


def test_only_claimant_can_answer_their_claim(client: Any, google_on: None) -> None:
    """Another signed-in account cannot submit answers on someone else's claim."""
    found = _report(client, "found", headers=_bearer("token-vikram"))
    assert found.status_code == 201, found.text
    claim = client.post(
        "/api/claims",
        json={"found_item_id": found.json()["item"]["id"]},
        headers=_bearer("token-asha"),
    )
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()["claim_id"]

    answers = {"answers": ["a", "b", "c"]}
    hijack = client.post(
        f"/api/claims/{claim_id}/answers", json=answers, headers=_bearer("token-vikram")
    )
    assert hijack.status_code == 403
    own = client.post(
        f"/api/claims/{claim_id}/answers", json=answers, headers=_bearer("token-asha")
    )
    assert own.status_code == 200
