"""IntakeAgent: extracts attributes, generates cached embeddings, and logs intake events.

Uses `GeminiService` with configured models (`GEMINI_MODEL` default ``gemini-3.8-flash``
for multimodal vision + structured JSON attribute separation; `GEMINI_EMBED_MODEL`
default ``gemini-embedding-001`` for batched embeddings) and emits structured JSON
logs for Google Cloud Logging.
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models import AgentEvent, Item
from app.services.ai_schemas import ALLOWED_CATEGORIES
from app.services.gemini import gemini_service
from app.services.structured_logging import get_structured_logger

logger = get_structured_logger(__name__, default_agent="IntakeAgent")

_INTAKE_SIGNATURE_MAX = 1024
_INTAKE_SIGNATURE_LOCK = threading.Lock()
_INTAKE_SIGNATURE_CACHE: OrderedDict[int, str] = OrderedDict()


def _compute_intake_signature(item: Item, raw_bytes: bytes | None) -> str:
    """Compute a deterministic digest of item intake inputs to skip unchanged re-embeds."""
    hasher = hashlib.sha256()
    hasher.update((item.title or "").strip().encode("utf-8"))
    hasher.update(b"\x00")
    hasher.update((item.description or "").strip().encode("utf-8"))
    hasher.update(b"\x00")
    hasher.update((item.image_path or "").encode("utf-8"))
    hasher.update(b"\x00")
    if raw_bytes:
        hasher.update(hashlib.sha256(raw_bytes).digest())
    return hasher.hexdigest()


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


class IntakeAgent:
    """Processes newly reported lost/found items using Gemini Vision/Text + embeddings."""

    @staticmethod
    def process(
        db: Session,
        item: Item,
        image_bytes: bytes | None = None,
    ) -> Item:
        """Extract public/private attrs, visual caption, and once-per-item embeddings."""
        started = time.perf_counter()

        raw_bytes = image_bytes
        if raw_bytes is None and item.image_path:
            img_file = Path(item.image_path)
            if img_file.is_file():
                raw_bytes = img_file.read_bytes()

        content_sig = _compute_intake_signature(item, raw_bytes)
        if item.id is not None and item.text_emb and item.image_emb and item.public_attrs:
            with _INTAKE_SIGNATURE_LOCK:
                cached_sig = _INTAKE_SIGNATURE_CACHE.get(item.id)
            if cached_sig == content_sig:
                logger.info(
                    "Skipping re-embedding for unchanged item (cache hit)",
                    extra={"agent": "IntakeAgent", "item_id": item.id},
                )
                return item

        extracted = gemini_service.extract_attributes(
            image_bytes=raw_bytes,
            title=item.title,
            description=item.description,
        )

        extracted_cat = str(extracted.get("category", "other")).strip().lower()
        if extracted_cat not in ALLOWED_CATEGORIES:
            extracted_cat = "other"

        # Respect explicit non-'other' category if already assigned (e.g. seeder), else use AI.
        if not item.category or item.category == "other":
            item.category = extracted_cat

        public_attrs = extracted.get("public_attrs") or {}
        private_attrs = extracted.get("private_attrs") or {}
        visual_caption = str(extracted.get("visual_caption") or "").strip()

        item.public_attrs = dict(public_attrs)
        item.private_attrs = dict(private_attrs)
        item.visual_caption = visual_caption

        public_text_bits = [str(v).strip() for v in item.public_attrs.values() if v]
        text_for_embedding = " ".join(
            part
            for part in [item.title, item.description, item.category, *public_text_bits]
            if part
        )

        if raw_bytes is not None and visual_caption and visual_caption != text_for_embedding:
            text_emb, image_emb = gemini_service.embed_texts([text_for_embedding, visual_caption])
            item.text_emb = text_emb
            item.image_emb = image_emb
        else:
            item.text_emb = gemini_service.embed_text(text_for_embedding)
            item.image_emb = list(item.text_emb)

        db.add(item)
        db.flush()

        if item.id is not None:
            with _INTAKE_SIGNATURE_LOCK:
                _INTAKE_SIGNATURE_CACHE[item.id] = content_sig
                _INTAKE_SIGNATURE_CACHE.move_to_end(item.id)
                while len(_INTAKE_SIGNATURE_CACHE) > _INTAKE_SIGNATURE_MAX:
                    _INTAKE_SIGNATURE_CACHE.popitem(last=False)

        duration_ms = int((time.perf_counter() - started) * 1000)
        _safe_log_event(
            db,
            agent="IntakeAgent",
            action="intake_processed",
            detail={
                "category": item.category,
                "title_suggestion": str(extracted.get("title_suggestion") or "").strip(),
                "has_image": raw_bytes is not None,
                "mock_mode": gemini_service.is_mock_mode(),
                "public_keys": sorted(k for k, v in item.public_attrs.items() if v),
                "private_keys_count": sum(1 for v in item.private_attrs.values() if v),
            },
            item_id=item.id,
            duration_ms=duration_ms,
        )
        logger.info(
            "IntakeAgent processed category=%s duration_ms=%d",
            item.category,
            duration_ms,
            extra={"agent": "IntakeAgent", "item_id": item.id},
        )
        return item
