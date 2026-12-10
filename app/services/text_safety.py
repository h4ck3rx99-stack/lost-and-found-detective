"""Text safety helpers: strip markup from user input and redact secrets/PII from logs."""

from __future__ import annotations

import html
import re

_API_KEY_RE = re.compile(r"AIza[0-9A-Za-z_-]{20,}")
_QUERY_KEY_RE = re.compile(r"([?&](?:key|api_key)=)[^&\s]+", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{6,}\d)(?!\w)")
_SCRIPT_STYLE_RE = re.compile(
    r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>", re.IGNORECASE | re.DOTALL
)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def redact_sensitive_text(message: str) -> str:
    """Redact API keys, query key params, emails, and phone numbers from logs."""
    cleaned = _API_KEY_RE.sub("[REDACTED_API_KEY]", message)
    cleaned = _QUERY_KEY_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
    cleaned = _PHONE_RE.sub("[REDACTED_CONTACT]", cleaned)
    return cleaned


def sanitize_plain_text(value: str, max_len: int = 2000) -> str:
    """Strip HTML/script markup and control characters, then enforce max length."""
    if not value:
        return ""
    text = html.unescape(str(value))
    text = _SCRIPT_STYLE_RE.sub(" ", text)
    text = _HTML_TAG_RE.sub(" ", text)
    text = _CONTROL_CHARS_RE.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        text = text[:max_len].rstrip()
    return text
