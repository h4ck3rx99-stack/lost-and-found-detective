"""Efficiency tests: embedding call caching, pagination limits, and event caps."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tests.conftest import make_test_image_bytes


def test_reading_items_and_matches_does_not_recall_embed(
    client: Any, monkeypatch: Any
) -> None:
    """Embedding is computed once at intake and never re-called on read/match queries."""
    from app.services.gemini import gemini_service

    embed_calls = 0
    original_embed = gemini_service.embed_text
    original_embed_batch = gemini_service.embed_texts

    def _counting_embed(text: str) -> list[float]:
        nonlocal embed_calls
        embed_calls += 1
        return original_embed(text)

    def _counting_embed_batch(texts: list[str]) -> list[list[float]]:
        nonlocal embed_calls
        embed_calls += 1
        return original_embed_batch(texts)

    monkeypatch.setattr(gemini_service, "embed_texts", _counting_embed_batch)

    monkeypatch.setattr(gemini_service, "embed_text", _counting_embed)

    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    r = client.post(
        "/api/items",
        data={
            "type": "lost",
            "title": "Efficiency Test Bottle",
            "description": "Blue bottle for embed count check",
            "location_name": "Library",
            "occurred_at": now.isoformat(),
            "reporter_name": "Tester",
            "reporter_contact": "eff@svyasa.edu.in",
        },
        files={"image": ("item.jpg", make_test_image_bytes(), "image/jpeg")},
    )
    assert r.status_code in (200, 201), r.text
    item_id = r.json()["item"]["id"]
    calls_after_intake = embed_calls
    assert calls_after_intake >= 1

    # Repeated reads & match lookups must NOT invoke embed_text again
    for ep in (
        "/api/items",
        f"/api/items/{item_id}",
        f"/api/items/{item_id}/matches",
        "/api/stats",
    ):
        resp = client.get(ep)
        assert resp.status_code == 200
    assert embed_calls == calls_after_intake


def test_items_list_respects_limit_and_max_50(client: Any) -> None:
    """GET /api/items enforces default/explicit limit and caps at 50."""
    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    for idx in range(5):
        r = client.post(
            "/api/items",
            data={
                "type": "lost",
                "title": f"Paginated Item {idx}",
                "description": "Item for pagination limit test",
                "location_name": "Library",
                "occurred_at": now.isoformat(),
                "reporter_name": "Tester",
                "reporter_contact": f"page{idx}@svyasa.edu.in",
            },
            files={"image": ("item.jpg", make_test_image_bytes(), "image/jpeg")},
        )
        assert r.status_code in (200, 201)

    r_limited = client.get("/api/items?limit=2")
    assert r_limited.status_code == 200
    assert len(r_limited.json()) <= 2

    r_over = client.get("/api/items?limit=100")
    assert r_over.status_code in (200, 422)
    if r_over.status_code == 200:
        assert len(r_over.json()) <= 50


def test_events_endpoint_caps_at_200(client: Any) -> None:
    """Events endpoints accept limit <= 200 and reject or cap limit > 200."""
    r_ok = client.get("/api/events/recent?limit=200")
    assert r_ok.status_code == 200

    r_over = client.get("/api/events/recent?limit=500")
    assert r_over.status_code in (200, 422)
    if r_over.status_code == 200:
        assert len(r_over.json()) <= 200
