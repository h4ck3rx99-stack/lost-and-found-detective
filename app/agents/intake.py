"""IntakeAgent: extracts attributes, generates embeddings, and logs intake events."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models import AgentEvent, Item
from app.services.gemini import ALLOWED_CATEGORIES, gemini_service

logger = logging.getLogger(__name__)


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
        """Extract public/private attrs, visual caption, and embeddings for an Item."""
        started = time.perf_counter()

        raw_bytes = image_bytes
        if raw_bytes is None and item.image_path:
            img_file = Path(item.image_path)
            if img_file.is_file():
                raw_bytes = img_file.read_bytes()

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

        item.text_emb = gemini_service.embed_text(text_for_embedding)
        if raw_bytes is not None and visual_caption:
            item.image_emb = gemini_service.embed_text(visual_caption)
        else:
            item.image_emb = list(item.text_emb)

        db.add(item)
        db.flush()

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
            "IntakeAgent processed item_id=%s category=%s in %dms",
            item.id,
            item.category,
            duration_ms,
        )
        return item
