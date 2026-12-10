"""Privacy-by-design tests: ensure private_attrs, raw image_path,
reporter_contact, and claim answers never leak through public endpoints.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from tests.conftest import make_test_image_bytes


def _assert_no_leaks(payload: Any, secrets: list[str], endpoint: str) -> None:
    """Recursively serialize JSON payload and assert no secret substring leaks."""
    serialized = json.dumps(payload, default=str)
    for secret in secrets:
        assert secret not in serialized, (
            f"Privacy leak! Secret {secret!r} found in response from {endpoint}"
        )


def test_public_endpoints_never_leak_private_data(client: Any, db_session: Any) -> None:
    """Verify every public endpoint strips private_attrs, contacts, raw paths, and answers."""
    from app.models import Item

    finder_contact = "secret.finder.999@svyasa.edu.in"
    loser_contact = "secret.loser.111@svyasa.edu.in"
    now = datetime(2026, 12, 10, 9, 0, 0, tzinfo=timezone.utc)

    # 1. Report a lost item
    lost_resp = client.post(
        "/api/items",
        data={
            "type": "lost",
            "title": "Blue Milton Water Bottle",
            "description": "Lost near Main Library 2nd floor",
            "location_name": "Main Library",
            "occurred_at": now.isoformat(),
            "reporter_name": "Aarav",
            "reporter_contact": loser_contact,
        },
        files={"image": ("lost_bottle.jpg", make_test_image_bytes((20, 90, 200)), "image/jpeg")},
    )
    assert lost_resp.status_code in (200, 201), lost_resp.text
    lost_id = lost_resp.json()["item"]["id"]

    # 2. Report a found item with an image
    found_resp = client.post(
        "/api/items",
        data={
            "type": "found",
            "title": "Blue Insulated Steel Bottle",
            "description": "Found a blue bottle on a library desk",
            "location_name": "Main Library",
            "occurred_at": (now + timedelta(minutes=30)).isoformat(),
            "reporter_name": "Priya",
            "reporter_contact": finder_contact,
        },
        files={"image": ("found_bottle.jpg", make_test_image_bytes((25, 95, 210)), "image/jpeg")},
    )
    assert found_resp.status_code in (200, 201), found_resp.text
    found_id = found_resp.json()["item"]["id"]

    # Inject explicit sentinel private_attrs in DB to guarantee deterministic leak detection.
    found_obj = db_session.query(Item).filter(Item.id == found_id).one()
    sentinel_private = {
        "sticker": "SECRET_POKEMON_PIKACHU_99",
        "engraving": "SECRET_ENGRAVING_XY77",
        "cap_inside": "SECRET_BLUE_SILICONE_RING_42",
    }
    found_obj.private_attrs = sentinel_private
    db_session.commit()
    db_session.refresh(found_obj)

    raw_found_image_path = found_obj.image_path or ""
    assert found_obj.public_image_path != raw_found_image_path or not raw_found_image_path

    # 3. Start a claim and submit an answer containing a sentinel secret
    claim_resp = client.post(
        "/api/claims",
        json={
            "found_item_id": found_id,
            "lost_item_id": lost_id,
            "claimant_name": "Aarav",
            "claimant_contact": loser_contact,
        },
    )
    assert claim_resp.status_code in (200, 201), claim_resp.text
    claim_id = claim_resp.json()["claim_id"]

    # Unapproved claim must NOT serve the full unblurred image
    img_before = client.get(f"/api/claims/{claim_id}/image")
    assert img_before.status_code in (400, 401, 403, 404)

    secret_answer = "SECRET_CLAIM_ANSWER_PIKACHU_99"
    ans_resp = client.post(
        f"/api/claims/{claim_id}/answers",
        json={"answers": [secret_answer, "wrong_2", "wrong_3"]},
    )
    assert ans_resp.status_code == 200, ans_resp.text

    private_secrets = [
        "SECRET_POKEMON_PIKACHU_99",
        "SECRET_ENGRAVING_XY77",
        "SECRET_BLUE_SILICONE_RING_42",
        secret_answer,
        finder_contact,
        loser_contact,
    ]
    if raw_found_image_path:
        private_secrets.append(raw_found_image_path)

    # 4. Probe EVERY public endpoint
    public_endpoints = [
        "/api/items",
        "/api/items?type=found",
        "/api/items?q=bottle",
        f"/api/items/{found_id}",
        f"/api/items/{lost_id}",
        f"/api/items/{found_id}/matches",
        f"/api/items/{lost_id}/matches",
        "/api/events",
        "/api/events/recent?limit=50",
        "/api/stats",
    ]
    for ep in public_endpoints:
        resp = client.get(ep)
        assert resp.status_code == 200, f"{ep} failed: {resp.text}"
        data = resp.json()
        _assert_no_leaks(data, private_secrets, ep)

    # 5. /api/my/items must also never expose private_attrs or raw found image_path
    my_items_resp = client.get(f"/api/my/items?contact={finder_contact}")
    assert my_items_resp.status_code == 200
    _assert_no_leaks(
        my_items_resp.json(),
        [
            "SECRET_POKEMON_PIKACHU_99",
            "SECRET_ENGRAVING_XY77",
            "SECRET_BLUE_SILICONE_RING_42",
            secret_answer,
            loser_contact,
        ]
        + ([raw_found_image_path] if raw_found_image_path else []),
        "/api/my/items",
    )

    # 6. Loser's notifications must never contain finder's contact or private_attrs
    notif_resp = client.get(f"/api/notifications?contact={loser_contact}")
    assert notif_resp.status_code == 200
    _assert_no_leaks(
        notif_resp.json(),
        [
            "SECRET_POKEMON_PIKACHU_99",
            "SECRET_ENGRAVING_XY77",
            "SECRET_BLUE_SILICONE_RING_42",
            finder_contact,
        ]
        + ([raw_found_image_path] if raw_found_image_path else []),
        "/api/notifications",
    )

    # 7. Ensure ItemPublic schema keys do not include private fields
    detail_keys = set(client.get(f"/api/items/{found_id}").json().keys())
    forbidden_keys = {"private_attrs", "reporter_contact", "image_path"}
    assert detail_keys.isdisjoint(forbidden_keys), (
        f"Forbidden keys exposed in ItemPublic: {detail_keys & forbidden_keys}"
    )
