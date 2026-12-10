"""Tests for VerifierAgent ownership verification, lockouts, and fraud flags."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tests.conftest import make_test_image_bytes


def _create_found_item(client: Any, db_session: Any, contact: str = "finder@svyasa.edu.in") -> int:
    """Create a found item with deterministic private_attrs for verification tests."""
    from app.models import Item

    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    resp = client.post(
        "/api/items",
        data={
            "type": "found",
            "title": "Black boAt Earbuds Case",
            "description": "Found a black earbuds charging case near Cafeteria",
            "location_name": "Cafeteria",
            "occurred_at": now.isoformat(),
            "reporter_name": "Rohan",
            "reporter_contact": contact,
        },
        files={"image": ("item.jpg", make_test_image_bytes(), "image/jpeg")},
    )
    assert resp.status_code in (200, 201), resp.text
    item_id = resp.json()["item"]["id"]

    item = db_session.query(Item).filter(Item.id == item_id).one()
    item.private_attrs = {
        "scratch": "diagonal scratch on lid",
        "serial_suffix": "BT942",
        "ear_tip_color": "neon green",
    }
    db_session.commit()
    return item_id


def test_correct_answers_approve_and_issue_handoff(client: Any, db_session: Any) -> None:
    """Submitting matching answers approves the claim and returns handoff code + QR."""
    found_id = _create_found_item(client, db_session)

    claim_resp = client.post(
        "/api/claims",
        json={
            "found_item_id": found_id,
            "claimant_name": "Ananya",
            "claimant_contact": "ananya@svyasa.edu.in",
        },
    )
    assert claim_resp.status_code in (200, 201), claim_resp.text
    data = claim_resp.json()
    assert len(data["questions"]) == 3
    claim_id = data["claim_id"]

    ans_resp = client.post(
        f"/api/claims/{claim_id}/answers",
        json={
            "answers": [
                "diagonal scratch on lid",
                "BT942",
                "neon green",
            ]
        },
    )
    assert ans_resp.status_code == 200, ans_resp.text
    body = ans_resp.json()
    assert body["status"] == "approved"
    assert body["score"] >= 0.70
    assert body.get("handoff") is not None
    assert body["handoff"]["code"]
    assert body["handoff"]["qr_png_base64"]


def test_wrong_answers_reject_and_three_failures_lock(client: Any, db_session: Any) -> None:
    """Wrong answers reject; 3 failed attempts lock the claim and further attempts return 429."""
    found_id = _create_found_item(client, db_session)

    claim_resp = client.post(
        "/api/claims",
        json={
            "found_item_id": found_id,
            "claimant_name": "Vikram",
            "claimant_contact": "vikram@svyasa.edu.in",
        },
    )
    assert claim_resp.status_code in (200, 201)
    claim_id = claim_resp.json()["claim_id"]

    wrong = {"answers": ["completely wrong 1", "completely wrong 2", "completely wrong 3"]}

    # Attempt 1 & 2: rejected
    for expected_left in (2, 1):
        r = client.post(f"/api/claims/{claim_id}/answers", json=wrong)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "rejected"
        assert r.json()["score"] < 0.70
        assert r.json()["attempts_left"] == expected_left

    # Attempt 3: locked
    r3 = client.post(f"/api/claims/{claim_id}/answers", json=wrong)
    assert r3.status_code in (200, 409, 423, 429), r3.text
    if r3.status_code == 200:
        assert r3.json()["status"] == "locked"
        assert r3.json()["attempts_left"] == 0

    # Attempt 4 after lock: must reject (423/409 per CONTRACT.md or 429)
    r4 = client.post(f"/api/claims/{claim_id}/answers", json=wrong)
    assert r4.status_code in (409, 423, 429), r4.text


def test_reporter_cannot_claim_own_found_item(client: Any, db_session: Any) -> None:
    """The person who reported a found item cannot open a claim on it."""
    finder_contact = "self.finder@svyasa.edu.in"
    found_id = _create_found_item(client, db_session, contact=finder_contact)

    resp = client.post(
        "/api/claims",
        json={
            "found_item_id": found_id,
            "claimant_name": "Rohan",
            "claimant_contact": finder_contact,
        },
    )
    assert resp.status_code in (400, 403), resp.text


def test_two_claimants_flag_item(client: Any, db_session: Any) -> None:
    """Two different claimants with active claims on the same item flag it for review."""
    found_id = _create_found_item(client, db_session)

    r1 = client.post(
        "/api/claims",
        json={
            "found_item_id": found_id,
            "claimant_name": "Claimant One",
            "claimant_contact": "c1@svyasa.edu.in",
        },
    )
    assert r1.status_code in (200, 201), r1.text

    r2 = client.post(
        "/api/claims",
        json={
            "found_item_id": found_id,
            "claimant_name": "Claimant Two",
            "claimant_contact": "c2@svyasa.edu.in",
        },
    )
    assert r2.status_code in (200, 201), r2.text

    item_resp = client.get(f"/api/items/{found_id}")
    assert item_resp.status_code == 200
    assert item_resp.json()["status"] == "flagged"
