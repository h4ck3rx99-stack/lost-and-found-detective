"""Single-line JSON logging that Google Cloud Logging parses into structured entries.

Every message is passed through ``redact_sensitive_text`` so API keys, emails and phone
numbers never reach the logs.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from app.services.text_safety import redact_sensitive_text

APP_LOGGER_NAME = "app"
_CONTEXT_FIELDS = ("action", "item_id", "claim_id")


class CloudRunJsonFormatter(logging.Formatter):
    """Format log records as single-line JSON for Google Cloud Logging on Cloud Run."""

    def __init__(self, default_agent: str = "Application") -> None:
        super().__init__()
        self.default_agent = default_agent

    def format(self, record: logging.LogRecord) -> str:
        """Serialize a record with severity, redacted message, agent and request context."""
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": redact_sensitive_text(record.getMessage()),
            "agent": getattr(record, "agent", self.default_agent),
        }
        for field in _CONTEXT_FIELDS:
            payload[field] = getattr(record, field, None)
        duration_ms = getattr(record, "duration_ms", None)
        if duration_ms is not None:
            payload["duration_ms"] = duration_ms
        if record.exc_info:
            payload["exception"] = redact_sensitive_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str, ensure_ascii=False)


def _attach_json_handler(target: logging.Logger, default_agent: str) -> None:
    """Give `target` one stdout JSON handler (idempotent) and stop propagation."""
    if not any(isinstance(h.formatter, CloudRunJsonFormatter) for h in target.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(CloudRunJsonFormatter(default_agent=default_agent))
        target.addHandler(handler)
    if target.level == logging.NOTSET:
        target.setLevel(logging.INFO)
    target.propagate = False


def get_structured_logger(name: str, default_agent: str = "Application") -> logging.Logger:
    """Return a logger emitting redacted structured JSON lines to stdout."""
    structured = logging.getLogger(name)
    _attach_json_handler(structured, default_agent)
    return structured


def configure_structured_logging() -> None:
    """Route the whole ``app`` logger hierarchy through the JSON formatter."""
    _attach_json_handler(logging.getLogger(APP_LOGGER_NAME), "Application")
