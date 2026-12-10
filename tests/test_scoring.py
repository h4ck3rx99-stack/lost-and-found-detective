"""Unit tests for matching score formula, gates, geo, and time decay."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest


def _extract(result: Any, key: str) -> Any:
    """Read a field from either a dict-like or attribute-like score result."""
    if isinstance(result, dict):
        return result[key]
    return getattr(result, key)


def _score_pair(lost: Any, found: Any) -> Any:
    """Invoke MatcherAgent.score_pair or module-level score_pair."""
    from app.agents import matcher

    if hasattr(matcher, "score_pair"):
        return matcher.score_pair(lost, found)
    agent = matcher.MatcherAgent()
    return agent.score_pair(lost, found)


def _make_item(**overrides: Any) -> SimpleNamespace:
    """Build a lightweight item-like object for pure scoring tests."""
    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    emb = [1.0, 0.0, 0.0, 0.0]
    defaults: dict[str, Any] = {
        "id": 1,
        "type": "lost",
        "title": "Blue Milton Water Bottle",
        "description": "Insulated blue steel bottle with Pikachu sticker",
        "category": "bottle",
        "public_attrs": {"color": "blue", "brand": "Milton"},
        "private_attrs": {},
        "image_emb": emb,
        "text_emb": emb,
        "location_name": "Main Library",
        "lat": 12.8910,
        "lng": 77.5010,
        "occurred_at": now,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_weights_sum_to_one() -> None:
    """Matching weights (image, text, location, time) must sum to exactly 1.0."""
    from app.agents import matcher

    w_image = getattr(matcher, "WEIGHT_IMAGE", 0.35)
    w_text = getattr(matcher, "WEIGHT_TEXT", 0.30)
    w_loc = getattr(matcher, "WEIGHT_LOCATION", 0.20)
    w_time = getattr(matcher, "WEIGHT_TIME", 0.15)
    assert math.isclose(w_image + w_text + w_loc + w_time, 1.0, rel_tol=1e-6)


def test_identical_items_score_above_0_9() -> None:
    """Identical lost and found items at the same spot and time score > 0.9."""
    now = datetime(2026, 12, 10, 10, 0, 0, tzinfo=timezone.utc)
    lost = _make_item(id=1, type="lost", occurred_at=now)
    found = _make_item(id=2, type="found", occurred_at=now + timedelta(minutes=15))

    res = _score_pair(lost, found)
    assert _extract(res, "category_gate") is True
    assert _extract(res, "total_score") > 0.9


def test_category_mismatch_returns_zero() -> None:
    """Different categories fail the hard category gate and produce score 0."""
    lost = _make_item(id=1, type="lost", category="bottle")
    found = _make_item(id=2, type="found", category="earphones")

    res = _score_pair(lost, found)
    assert _extract(res, "category_gate") is False
    assert _extract(res, "total_score") == 0.0


def test_found_before_lost_beyond_two_hours_returns_zero() -> None:
    """Found timestamp > 2 hours before lost timestamp fails time gate (score 0)."""
    now = datetime(2026, 12, 10, 12, 0, 0, tzinfo=timezone.utc)
    lost = _make_item(id=1, type="lost", occurred_at=now)
    found = _make_item(id=2, type="found", occurred_at=now - timedelta(hours=3))

    res = _score_pair(lost, found)
    assert _extract(res, "time_score") == 0.0
    assert _extract(res, "total_score") == 0.0


def test_location_score_same_name_and_distance_decay() -> None:
    """Same location_name returns 1.0; different locations decay exponentially."""
    from app.services.geo import location_score

    same = location_score("Main Library", 12.891, 77.501, "Main Library", 12.895, 77.505)
    assert same == pytest.approx(1.0, abs=1e-6)

    near = location_score("Main Library", 12.8910, 77.5010, "Cafeteria", 12.8920, 77.5010)
    far = location_score("Main Library", 12.8910, 77.5010, "Sports Complex", 12.9050, 77.5150)
    assert 0.0 < far < near < 1.0


def test_time_score_decays_over_days() -> None:
    """Time score is ~1.0 at 0 days and decays exponentially over 1, 7, and 14 days."""
    now = datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc)
    lost = _make_item(id=1, type="lost", occurred_at=now)

    res_same = _score_pair(lost, _make_item(id=2, type="found", occurred_at=now))
    res_3d = _score_pair(
        lost, _make_item(id=3, type="found", occurred_at=now + timedelta(days=3))
    )
    res_14d = _score_pair(
        lost, _make_item(id=4, type="found", occurred_at=now + timedelta(days=14))
    )

    t0 = _extract(res_same, "time_score")
    t3 = _extract(res_3d, "time_score")
    t14 = _extract(res_14d, "time_score")

    assert t0 == pytest.approx(1.0, abs=1e-3)
    assert t3 == pytest.approx(math.exp(-3.0 / 7.0), abs=0.05)
    assert 0.0 < t14 < t3 < t0
