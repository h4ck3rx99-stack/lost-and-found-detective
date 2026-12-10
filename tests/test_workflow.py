"""End-to-end agentic workflow test: lost -> found -> match -> claim -> handoff -> returned."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from tests.conftest import make_test_image_bytes


def test_full_recovery_workflow_and_agent_event_timeline(
    client: Any, db_session: Any
) -> None:
    """Walk through the complete recovery lifecycle and verify ordered AgentEvents."""
    from app.models import Item

    now = datetime(2026, 12, 10, 9, 30, 0, tzinfo=timezone.utc)

    # 1. Report lost item
    lost_resp = client.post(
        "/api/items",
        data={
            "type": "lost",
            "title": "Grey Wildcraft Backpack",
            "description": "Grey 30L Wildcraft laptop bag with a red climbing carabiner",
            "location_name": "Main Library",
            "occurred_at": now.isoformat(),
            "reporter_name": "Sneha",
            "reporter_contact": "sneha@svyasa.edu.in",
        },
        files={"image": ("bag_lost.jpg", make_test_image_bytes((120, 120, 130)), "image/jpeg")},
    )
    assert lost_resp.status_code in (200, 201), lost_resp.text
    lost_id = lost_resp.json()["item"]["id"]

    # 2. Report matching found item
    found_resp = client.post(
        "/api/items",
        data={
            "type": "found",
            "title": "Grey Wildcraft Laptop Backpack",
            "description": "Found grey Wildcraft backpack near library reading hall",
            "location_name": "Main Library",
            "occurred_at": (now + timedelta(minutes=25)).isoformat(),
            "reporter_name": "Arjun",
            "reporter_contact": "arjun@svyasa.edu.in",
        },
        files={"image": ("bag_found.jpg", make_test_image_bytes((125, 125, 135)), "image/jpeg")},
    )
    assert found_resp.status_code in (200, 201), found_resp.text
    found_data = found_resp.json()
    found_id = found_data["item"]["id"]

    # 3. Verify match exists
    matches_resp = client.get(f"/api/items/{found_id}/matches")
    assert matches_resp.status_code == 200
    matches = matches_resp.json()
    assert len(matches) >= 1
    assert any(m["lost_item_id"] == lost_id for m in matches)

    # Set deterministic private_attrs on the found item for verification
    found_obj = db_session.query(Item).filter(Item.id == found_id).one()
    found_obj.private_attrs = {
        "keychain": "red carabiner",
        "pocket_item": "blue lab notebook",
        "zipper": "broken front zip pull",
    }
    db_session.commit()

    # 4. Open claim
    claim_resp = client.post(
        "/api/claims",
        json={
            "found_item_id": found_id,
            "lost_item_id": lost_id,
            "claimant_name": "Sneha",
            "claimant_contact": "sneha@svyasa.edu.in",
        },
    )
    assert claim_resp.status_code in (200, 201), claim_resp.text
    claim_id = claim_resp.json()["claim_id"]
    assert len(claim_resp.json()["questions"]) == 3

    # 5. Submit correct answers -> approved + handoff code
    ans_resp = client.post(
        f"/api/claims/{claim_id}/answers",
        json={"answers": ["red carabiner", "blue lab notebook", "broken front zip pull"]},
    )
    assert ans_resp.status_code == 200, ans_resp.text
    ans_data = ans_resp.json()
    assert ans_data["status"] == "approved"
    code = ans_data["handoff"]["code"]

    # 6. Redeem handoff code -> both items returned
    handoff_resp = client.post("/api/handoff/verify", json={"code": code})
    assert handoff_resp.status_code == 200, handoff_resp.text
    assert handoff_resp.json()["ok"] is True
    assert handoff_resp.json()["item"]["status"] == "returned"
    assert client.get(f"/api/items/{lost_id}").json()["status"] == "returned"

    # 7. Verify AgentEvents exist for every agent in chronological order
    events_resp = client.get("/api/events/recent?limit=100")
    assert events_resp.status_code == 200
    events = events_resp.json()
    assert len(events) >= 5

    # Normalize order (ascending by id/created_at)
    ordered = sorted(events, key=lambda e: e["id"])
    agents_seen = [e["agent"] for e in ordered]

    expected_agents = [
        "IntakeAgent",
        "MatcherAgent",
        "NotifierAgent",
        "VerifierAgent",
        "HandoffAgent",
    ]
    for agent_name in expected_agents:
        assert agent_name in agents_seen, f"Missing AgentEvent for {agent_name}"

    # IntakeAgent must precede VerifierAgent, which must precede HandoffAgent
    assert agents_seen.index("IntakeAgent") < agents_seen.index("VerifierAgent")
    assert agents_seen.index("VerifierAgent") < agents_seen.index("HandoffAgent")

    # Stats endpoint reflects returned item
    stats = client.get("/api/stats").json()
    assert stats["returned"] >= 1
