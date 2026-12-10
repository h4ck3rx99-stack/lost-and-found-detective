"""MatcherAgent: hard-gated multimodal + spatio-temporal candidate matching.

Pre-filters candidates in SQL to open items of the opposite type and same
category before scoring stored embeddings, then generates match explanations
using `GEMINI_MODEL` (default ``gemini-3.8-flash``) and emits structured JSON
logs for Google Cloud Logging.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models import AgentEvent, Item, Match
from app.services.gemini import gemini_service
from app.services.geo import location_score
from app.services.structured_logging import get_structured_logger

logger = get_structured_logger(__name__, default_agent="MatcherAgent")

WEIGHT_IMAGE: float = 0.35
WEIGHT_TEXT: float = 0.30
WEIGHT_LOCATION: float = 0.20
WEIGHT_TIME: float = 0.15
TEMPORAL_GRACE_HOURS: float = 2.0
TIME_DECAY_DAYS: float = 7.0


@dataclass(frozen=True)
class ScoreBreakdown:
    """Pure scoring result for a `(lost, found)` item pair."""

    total_score: float
    image_score: float
    text_score: float
    location_score: float
    time_score: float
    category_gate: bool


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive or aware datetime to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _cosine_similarity(vec_a: list[float] | None, vec_b: list[float] | None) -> float:
    """Compute cosine similarity clamped to `[0.0, 1.0]`."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b, strict=True))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    cosine = dot / (norm_a * norm_b)
    return max(0.0, min(1.0, float(cosine)))


def score_pair(lost: Any, found: Any) -> ScoreBreakdown:
    """Evaluate a `(lost, found)` item pair using the exact project scoring formula."""
    lost_cat = str(getattr(lost, "category", "") or "").strip().lower()
    found_cat = str(getattr(found, "category", "") or "").strip().lower()
    if not lost_cat or lost_cat != found_cat:
        return ScoreBreakdown(
            total_score=0.0,
            image_score=0.0,
            text_score=0.0,
            location_score=0.0,
            time_score=0.0,
            category_gate=False,
        )

    img_score = _cosine_similarity(
        getattr(lost, "image_emb", None),
        getattr(found, "image_emb", None),
    )
    txt_score = _cosine_similarity(
        getattr(lost, "text_emb", None),
        getattr(found, "text_emb", None),
    )
    lost_lat = getattr(lost, "lat", None)
    lost_lng = getattr(lost, "lng", None)
    found_lat = getattr(found, "lat", None)
    found_lng = getattr(found, "lng", None)
    loc_score = location_score(
        str(getattr(lost, "location_name", "") or ""),
        float(lost_lat) if lost_lat is not None else None,
        float(lost_lng) if lost_lng is not None else None,
        str(getattr(found, "location_name", "") or ""),
        float(found_lat) if found_lat is not None else None,
        float(found_lng) if found_lng is not None else None,
    )

    lost_dt = _ensure_utc(lost.occurred_at)
    found_dt = _ensure_utc(found.occurred_at)
    if found_dt < lost_dt - timedelta(hours=TEMPORAL_GRACE_HOURS):
        return ScoreBreakdown(
            total_score=0.0,
            image_score=round(img_score, 4),
            text_score=round(txt_score, 4),
            location_score=round(loc_score, 4),
            time_score=0.0,
            category_gate=True,
        )

    days_between = abs((found_dt - lost_dt).total_seconds()) / 86400.0
    t_score = math.exp(-days_between / TIME_DECAY_DAYS)

    total = (
        WEIGHT_IMAGE * img_score
        + WEIGHT_TEXT * txt_score
        + WEIGHT_LOCATION * loc_score
        + WEIGHT_TIME * t_score
    )
    return ScoreBreakdown(
        total_score=round(total, 4),
        image_score=round(img_score, 4),
        text_score=round(txt_score, 4),
        location_score=round(loc_score, 4),
        time_score=round(t_score, 4),
        category_gate=True,
    )


def _safe_log_event(
    db: Session,
    agent: str,
    action: str,
    detail: dict[str, Any],
    item_id: int | None = None,
    claim_id: int | None = None,
    duration_ms: int | None = None,
) -> None:
    """Log an AgentEvent via Agent B's events service, or insert directly if unavailable."""
    try:
        from app.services.events import log_event

        log_event(
            db,
            agent=agent,
            action=action,
            detail=detail,
            item_id=item_id,
            claim_id=claim_id,
            duration_ms=duration_ms,
        )
    except ImportError:
        event = AgentEvent(
            item_id=item_id,
            claim_id=claim_id,
            agent=agent,
            action=action,
            detail=detail,
            duration_ms=duration_ms,
        )
        db.add(event)
        db.flush()


class MatcherAgent:
    """Finds and persists scored candidate matches for a lost or found Item."""

    @staticmethod
    def score_pair(lost: Any, found: Any) -> ScoreBreakdown:
        """Expose `score_pair` via `MatcherAgent` as well as module scope."""
        return score_pair(lost, found)

    @staticmethod
    def find_matches(db: Session, item: Item) -> list[Match]:
        """Score `item` against open opposite-type same-category items and upsert matches."""
        overall_start = time.perf_counter()
        opposite_type = "found" if item.type == "lost" else "lost"
        item_category = str(item.category or "other").strip().lower()

        candidates = (
            db.query(Item)
            .filter(
                Item.type == opposite_type,
                Item.status == "open",
                func.lower(Item.category) == item_category,
                Item.id != item.id,
            )
            .all()
        )

        saved_matches: list[Match] = []
        for candidate in candidates:
            cand_start = time.perf_counter()
            lost_item = item if item.type == "lost" else candidate
            found_item = candidate if item.type == "lost" else item

            breakdown = score_pair(lost_item, found_item)
            saved = breakdown.total_score >= settings.MATCH_SAVE_THRESHOLD

            if saved:
                explanation = gemini_service.explain_match(
                    lost_summary=f"{lost_item.title} ({lost_item.location_name})",
                    found_summary=f"{found_item.title} ({found_item.location_name})",
                    scores={
                        "total_score": breakdown.total_score,
                        "image_score": breakdown.image_score,
                        "text_score": breakdown.text_score,
                        "location_score": breakdown.location_score,
                        "time_score": breakdown.time_score,
                    },
                )
                existing = (
                    db.query(Match)
                    .filter(
                        Match.lost_item_id == lost_item.id,
                        Match.found_item_id == found_item.id,
                    )
                    .one_or_none()
                )
                if existing is not None:
                    existing.total_score = breakdown.total_score
                    existing.image_score = breakdown.image_score
                    existing.text_score = breakdown.text_score
                    existing.location_score = breakdown.location_score
                    existing.time_score = breakdown.time_score
                    existing.category_gate = breakdown.category_gate
                    existing.explanation = explanation
                    match_row = existing
                else:
                    match_row = Match(
                        lost_item_id=lost_item.id,
                        found_item_id=found_item.id,
                        total_score=breakdown.total_score,
                        image_score=breakdown.image_score,
                        text_score=breakdown.text_score,
                        location_score=breakdown.location_score,
                        time_score=breakdown.time_score,
                        category_gate=breakdown.category_gate,
                        explanation=explanation,
                    )
                    db.add(match_row)

                if candidate.status == "open":
                    candidate.status = "matched"
                if item.status == "open":
                    item.status = "matched"

                db.flush()
                saved_matches.append(match_row)

            cand_ms = int((time.perf_counter() - cand_start) * 1000)
            _safe_log_event(
                db,
                agent="MatcherAgent",
                action="candidate_evaluated",
                detail={
                    "candidate_id": candidate.id,
                    "category_gate": breakdown.category_gate,
                    "total_score": breakdown.total_score,
                    "saved": saved,
                },
                item_id=item.id,
                duration_ms=cand_ms,
            )

        total_ms = int((time.perf_counter() - overall_start) * 1000)
        notify_eligible = sum(
            1 for m in saved_matches if m.total_score >= settings.MATCH_NOTIFY_THRESHOLD
        )
        top_score = max((m.total_score for m in saved_matches), default=0.0)
        _safe_log_event(
            db,
            agent="MatcherAgent",
            action="matching_completed",
            detail={
                "candidates_evaluated": len(candidates),
                "matches_saved": len(saved_matches),
                "notify_eligible": notify_eligible,
                "top_score": top_score,
            },
            item_id=item.id,
            duration_ms=total_ms,
        )

        logger.info(
            "MatcherAgent evaluated=%d saved=%d notify_eligible=%d duration_ms=%d",
            len(candidates),
            len(saved_matches),
            notify_eligible,
            total_ms,
            extra={"agent": "MatcherAgent", "item_id": item.id},
        )

        if not saved_matches:
            return []

        match_ids = [m.id for m in saved_matches]
        return (
            db.query(Match)
            .options(joinedload(Match.lost_item), joinedload(Match.found_item))
            .filter(Match.id.in_(match_ids))
            .order_by(Match.total_score.desc())
            .all()
        )
