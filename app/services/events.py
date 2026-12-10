"""Audit logging and timing helpers for autonomous agent events."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy.orm import Session

from app.models import AgentEvent

logger = logging.getLogger(__name__)

_FORBIDDEN_KEYS: frozenset[str] = frozenset(
    {
        "private_attrs",
        "answers",
        "raw_answers",
        "claim_answers",
        "reporter_contact",
        "claimant_contact",
        "recipient_contact",
        "image_path",
        "raw_image_path",
    }
)


def _sanitize_value(key: str, value: Any) -> Any:
    """Redact or summarize sensitive fields so secrets never reach AgentEvent.detail."""
    norm_key = key.strip().lower()
    if norm_key in _FORBIDDEN_KEYS:
        if isinstance(value, dict):
            return {"redacted_count": sum(1 for v in value.values() if v)}
        if isinstance(value, list):
            return {"redacted_count": len(value)}
        return "[REDACTED]"

    if isinstance(value, dict):
        return _sanitize_detail(value)
    if isinstance(value, list):
        return [
            _sanitize_detail(item) if isinstance(item, dict) else item
            for item in value
        ]
    return value


def _sanitize_detail(detail: dict[str, Any] | None) -> dict[str, Any]:
    """Return a privacy-safe copy of an AgentEvent detail dictionary."""
    if not detail:
        return {}
    sanitized: dict[str, Any] = {}
    for key, value in detail.items():
        norm_key = str(key).strip().lower()
        if norm_key == "private_attrs" and isinstance(value, dict):
            sanitized["private_attrs_count"] = sum(1 for v in value.values() if v)
            continue
        if norm_key in {"answers", "raw_answers", "claim_answers"} and isinstance(value, list):
            sanitized["answer_count"] = len(value)
            continue
        if norm_key in _FORBIDDEN_KEYS:
            continue
        sanitized[str(key)] = _sanitize_value(str(key), value)
    return sanitized


def log_event(
    db: Session,
    agent: str,
    action: str,
    detail: dict[str, Any] | None = None,
    item_id: int | None = None,
    claim_id: int | None = None,
    duration_ms: int | float | None = None,
) -> AgentEvent:
    """Persist a sanitized AgentEvent row and emit a structured application log."""
    safe_detail = _sanitize_detail(detail)
    safe_duration = int(round(duration_ms)) if duration_ms is not None else None

    event = AgentEvent(
        item_id=item_id,
        claim_id=claim_id,
        agent=agent,
        action=action,
        detail=safe_detail,
        duration_ms=safe_duration,
    )
    db.add(event)
    db.flush()

    logger.info(
        "agent_event agent=%s action=%s item_id=%s claim_id=%s duration_ms=%s",
        agent,
        action,
        item_id,
        claim_id,
        safe_duration,
    )
    return event


@contextmanager
def timed(
    agent: str,
    action: str,
    db: Session | None = None,
    item_id: int | None = None,
    claim_id: int | None = None,
    detail: dict[str, Any] | None = None,
) -> Iterator[dict[str, Any]]:
    """Measure block execution time and log an AgentEvent automatically on exit."""
    ctx: dict[str, Any] = {
        "db": db,
        "item_id": item_id,
        "claim_id": claim_id,
        "detail": dict(detail or {}),
        "duration_ms": 0,
        "skip_log": False,
    }
    started = time.perf_counter()
    error_exc: Exception | None = None
    try:
        yield ctx
    except Exception as exc:
        error_exc = exc
        raise
    finally:
        elapsed_ms = int(round((time.perf_counter() - started) * 1000))
        ctx["duration_ms"] = elapsed_ms
        target_db = ctx.get("db")
        if target_db is not None and not ctx.get("skip_log", False):
            event_detail = dict(ctx.get("detail") or {})
            event_action = action
            if error_exc is not None:
                event_action = f"{action}_error"
                event_detail["error_type"] = type(error_exc).__name__
            try:
                log_event(
                    target_db,
                    agent=agent,
                    action=event_action,
                    detail=event_detail,
                    item_id=ctx.get("item_id"),
                    claim_id=ctx.get("claim_id"),
                    duration_ms=elapsed_ms,
                )
            except Exception:  # noqa: BLE001
                logger.exception(
                    "Failed to record timed AgentEvent for %s.%s", agent, action
                )
