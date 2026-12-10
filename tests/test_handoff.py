"""Tests for HandoffAgent code generation, single-use redemption, expiry, and return status."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from tests.conftest import make_test_image_bytes


def _setup_approved_claim(client: Any, db_session: Any) -> tuple[int, int, int, str]:
    """Create a lost+found pair, approve a claim, and return (lost_id, found_id, claim_id, code)."""
    from app.models import Item

    now = datetime(2026, 12, 10, 8, 0, 0, tzinfo=timezone.utc)

    lost_resp = client.post(
        "/api/items",
        data={
            "type": "lost",
            "title": "Casio fx-991ES Calculator",
            "description": "Scientific calculator lost in Block A",
            "location_name": "Academic Block A",
            "occurred_at": now.isoformat(),
            "reporter_name": "Kiran",
            "reporter_contact": "kiran@svyasa.edu.in",
        },
        files={"image": ("item.jpg", make_test_image_bytes(), "image/jpeg")},
    )
    assert lost_resp.status_code in (200, 201), lost_resp.text
    lost_id = lost_resp.json()["item"]["id"]

    found_resp = client.post(
        "/api/items",
        data={
            "type": "found",
            "title": "Casio fx-991ES Plus Calculator",
            "description": "Found scientific calculator in Block A",
            "location_name": "Academic Block A",
            "occurred_at": (now + timedelta(minutes=20)).isoformat(),
            "reporter_name": "Meera",
            "reporter_contact": "meera@svyasa.edu.in",
        },
        files={"image": ("item.jpg", make_test_image_bytes(), "image/jpeg")},
    )
    assert found_resp.status_code in (200, 201), found_resp.text
    found_id = found_resp.json()["item"]["id"]

    found_obj = db_session.query(Item).filter(Item.id == found_id).one()
    found_obj.private_attrs = {
        "engraving": "KIRAN_2026",
        "back_cover": "missing battery screw",
        "case_sticker": "IEEE logo",
    }
    db_session.commit()

    claim_resp = client.post(
        "/api/claims",
        json={
            "found_item_id": found_id,
            "lost_item_id": lost_id,
            "claimant_name": "Kiran",
            "claimant_contact": "kiran@svyasa.edu.in",
        },
    )
    assert claim_resp.status_code in (200, 201), claim_resp.text
    claim_id = claim_resp.json()["claim_id"]

    ans_resp = client.post(
        f"/api/claims/{claim_id}/answers",
        json={"answers": ["KIRAN_2026", "missing battery screw", "IEEE logo"]},
    )
    assert ans_resp.status_code == 200, ans_resp.text
    body = ans_resp.json()
    assert body["status"] == "approved"
    code = body["handoff"]["code"]
    return lost_id, found_id, claim_id, code


def test_handoff_code_format() -> None:
    """Generated handoff codes must be uppercase alphanumeric/hyphen tokens."""
    from app.agents import handoff as handoff_mod

    if hasattr(handoff_mod, "generate_handoff_code"):
        code = handoff_mod.generate_handoff_code()
    else:
        agent = handoff_mod.HandoffAgent()
        code = agent.generate_code()

    assert isinstance(code, str)
    assert re.fullmatch(r"[A-Z0-9-]{6,24}", code), f"Unexpected handoff code format: {code!r}"


def test_handoff_single_use_and_marks_both_items_returned(
    client: Any, db_session: Any
) -> None:
    """Redeeming a valid code marks both lost and found items returned and blocks reuse."""
    lost_id, found_id, _claim_id, code = _setup_approved_claim(client, db_session)

    # First redemption succeeds
    r1 = client.post("/api/handoff/verify", json={"code": code})
    assert r1.status_code == 200, r1.text
    assert r1.json()["ok"] is True
    assert r1.json()["item"]["status"] == "returned"

    # Both found and lost items must now be "returned"
    found_detail = client.get(f"/api/items/{found_id}").json()
    lost_detail = client.get(f"/api/items/{lost_id}").json()
    assert found_detail["status"] == "returned"
    assert lost_detail["status"] == "returned"

    # Second redemption with same code must be rejected
    r2 = client.post("/api/handoff/verify", json={"code": code})
    assert r2.status_code in (400, 404, 409, 410), r2.text


def test_expired_handoff_code_rejected(client: Any, db_session: Any) -> None:
    """An expired handoff code must be rejected by /api/handoff/verify."""
    from app.models import Claim

    _lost_id, _found_id, claim_id, code = _setup_approved_claim(client, db_session)

    claim = db_session.query(Claim).filter(Claim.id == claim_id).one()
    old_time = datetime.now(timezone.utc) - timedelta(days=30)
    if hasattr(claim, "handoff_expires_at"):
        claim.handoff_expires_at = old_time
    elif hasattr(claim, "expires_at"):
        claim.expires_at = old_time
    else:
        claim.created_at = old_time
    db_session.commit()

    resp = client.post("/api/handoff/verify", json={"code": code})
    assert resp.status_code in (400, 410), resp.text
