"""Audit logging, structured Cloud JSON logging, rate limiting, and timing helpers."""

from __future__ import annotations

import json
import logging
import re
import sys
import threading
import time
from collections import defaultdict, deque
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import AgentEvent

_CLOUD_LOGGER_NAME = "app"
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
        "contact",
        "email",
        "phone",
        "image_path",
        "raw_image_path",
        "image_emb",
        "text_emb",
        "secret",
        "password",
        "token",
    }
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9-.]+")


class _CloudJsonFormatter(logging.Formatter):
    """Format log records as single-line JSON compatible with Google Cloud Logging."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in ("agent", "action", "item_id", "claim_id"):
            payload[field] = getattr(record, field, None)
        duration_ms = getattr(record, "duration_ms", None)
        if duration_ms is not None:
            payload["duration_ms"] = duration_ms
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_structured_logging() -> None:
    """Attach a stdout JSON StreamHandler to the `app` logger hierarchy once."""
    app_logger = logging.getLogger(_CLOUD_LOGGER_NAME)
    if not app_logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(_CloudJsonFormatter())
        app_logger.addHandler(handler)
        app_logger.setLevel(logging.INFO)
        app_logger.propagate = False


configure_structured_logging()


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client/contact."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_and_record(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: float,
    ) -> tuple[bool, int]:
        """Record a hit if under `limit` in `window_seconds`; return `(allowed, retry_after)`."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                oldest = bucket[0]
                retry_after = max(1, int(window_seconds - (now - oldest)) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0

    def clear(self) -> None:
        """Reset all tracked rate-limit buckets."""
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(
    key: str,
    *,
    limit: int,
    window_seconds: float,
    agent: str,
    action: str,
    item_id: int | None = None,
    claim_id: int | None = None,
) -> int | None:
    """Check sliding-window quota; return None if allowed or retry_after seconds if blocked."""
    allowed, retry_after = rate_limiter.check_and_record(
        key,
        limit=limit,
        window_seconds=window_seconds,
    )
    if not allowed:
        logger.warning(
            "rate_limit_exceeded",
            extra={
                "agent": agent,
                "action": action,
                "item_id": item_id,
                "claim_id": claim_id,
            },
        )
        return retry_after
    return None


def _redact_string(text: str) -> str:
    """Redact accidental email addresses inside free-text event metadata."""
    return _EMAIL_RE.sub("[REDACTED_CONTACT]", text)


def _sanitize_value(key: str, value: Any) -> Any:
    """Redact or summarize sensitive fields so secrets never reach AgentEvent.detail."""
    norm_key = key.strip().lower()
    if norm_key in _FORBIDDEN_KEYS or any(
        tok in norm_key for tok in ("private_attr", "answer", "contact", "image_path")
    ):
        if isinstance(value, dict):
            return {"redacted_count": sum(1 for v in value.values() if v)}
        if isinstance(value, list):
            return {"redacted_count": len(value)}
        return "[REDACTED]"

    if isinstance(value, str):
        return _redact_string(value)
    if isinstance(value, dict):
        return _sanitize_detail(value)
    if isinstance(value, list):
        return [
            _sanitize_detail(item)
            if isinstance(item, dict)
            else (_redact_string(item) if isinstance(item, str) else item)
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
        if norm_key in _FORBIDDEN_KEYS or any(
            tok in norm_key for tok in ("private_attr", "answer", "contact", "image_path")
        ):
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
    duration_ms: float | None = None,
) -> AgentEvent:
    """Persist a sanitized AgentEvent row and emit structured JSON to stdout."""
    safe_detail = _sanitize_detail(detail)
    safe_duration = round(duration_ms) if duration_ms is not None else None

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

    log_level = logging.ERROR if action == "error" or action.endswith("_error") else logging.INFO
    logger.log(
        log_level,
        "agent_event",
        extra={
            "agent": agent,
            "action": action,
            "item_id": item_id,
            "claim_id": claim_id,
            "duration_ms": safe_duration,
        },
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
        elapsed_ms = round((time.perf_counter() - started) * 1000)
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
            except Exception:
                logger.exception(
                    "Failed to record timed AgentEvent for %s.%s",
                    agent,
                    action,
                    extra={
                        "agent": agent,
                        "action": action,
                        "item_id": ctx.get("item_id"),
                        "claim_id": ctx.get("claim_id"),
                    },
                )
