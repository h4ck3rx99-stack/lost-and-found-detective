"""HandoffAgent: unambiguous handoff code issuance, QR PNG generation, and redemption."""

from __future__ import annotations

import base64
import hmac
import io
import logging
import secrets
from datetime import datetime, timedelta, timezone

import qrcode
from sqlalchemy.orm import Session, selectinload

from app.models import AgentEvent, Claim, Item
from app.services.events import log_event

logger = logging.getLogger(__name__)

# Unambiguous uppercase alphanumeric alphabet (excludes 0, O, 1, I).
SAFE_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
HANDOFF_CODE_LENGTH = 6
HANDOFF_EXPIRY_HOURS = 48


class HandoffError(Exception):
    """Domain error raised during handoff code issuance or redemption."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize a naive or aware datetime to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def generate_handoff_code(length: int = HANDOFF_CODE_LENGTH) -> str:
    """Generate an unambiguous uppercase alphanumeric handoff code without 0/O/1/I."""
    return "".join(secrets.choice(SAFE_CODE_ALPHABET) for _ in range(length))


class HandoffAgent:
    """Issues and redeems single-use, time-limited QR handoff codes."""

    @staticmethod
    def generate_code(length: int = HANDOFF_CODE_LENGTH) -> str:
        """Generate an unambiguous 6-character handoff code."""
        return generate_handoff_code(length)

    @staticmethod
    def generate_qr_base64(code: str) -> str:
        """Render a PNG QR code encoding `code` and return it as a base64 string."""
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=8,
            border=2,
        )
        qr.add_data(code)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("ascii")

    @classmethod
    def _is_expired(cls, db: Session, claim: Claim) -> bool:
        """Check whether a claim's handoff code has exceeded its 48-hour validity window."""
        now = datetime.now(timezone.utc)

        explicit_expiry = getattr(claim, "handoff_expires_at", None) or getattr(
            claim, "expires_at", None
        )
        if explicit_expiry is not None:
            return now > _ensure_utc(explicit_expiry)

        issued_at = getattr(claim, "handoff_issued_at", None)
        if issued_at is not None:
            return now - _ensure_utc(issued_at) > timedelta(hours=HANDOFF_EXPIRY_HOURS)

        # Anchor on claim.created_at (supports direct DB expiry mutations) and also issued event.
        if (
            claim.created_at is not None
            and now - _ensure_utc(claim.created_at) > timedelta(hours=HANDOFF_EXPIRY_HOURS)
        ):
            return True

        issued_event = (
            db.query(AgentEvent)
            .filter(
                AgentEvent.claim_id == claim.id,
                AgentEvent.agent == "HandoffAgent",
                AgentEvent.action == "code_issued",
            )
            .order_by(AgentEvent.id.desc())
            .first()
        )
        if issued_event is not None and issued_event.created_at is not None:
            return now - _ensure_utc(issued_event.created_at) > timedelta(
                hours=HANDOFF_EXPIRY_HOURS
            )

        return False

    @classmethod
    def issue(cls, db: Session, claim: Claim) -> dict[str, str]:
        """Issue a unique 6-char handoff code and QR PNG base64 for an approved claim."""
        if claim.status != "approved":
            raise HandoffError(
                409,
                "Handoff code can only be issued for an approved claim.",
            )

        if claim.handoff_code and not claim.handoff_used and not cls._is_expired(db, claim):
            return {
                "code": claim.handoff_code,
                "qr_png_base64": cls.generate_qr_base64(claim.handoff_code),
            }

        code = ""
        for _ in range(25):
            candidate = cls.generate_code()
            exists = (
                db.query(Claim.id)
                .filter(Claim.handoff_code == candidate)
                .first()
            )
            if exists is None:
                code = candidate
                break

        if not code:
            raise HandoffError(500, "Could not allocate a unique handoff code.")

        claim.handoff_code = code
        claim.handoff_used = False
        claim.handoff_expires_at = datetime.now(timezone.utc) + timedelta(
            hours=HANDOFF_EXPIRY_HOURS
        )
        db.flush()

        qr_b64 = cls.generate_qr_base64(code)
        log_event(
            db,
            agent="HandoffAgent",
            action="code_issued",
            detail={
                "code_length": len(code),
                "expires_in_hours": HANDOFF_EXPIRY_HOURS,
            },
            item_id=claim.found_item_id,
            claim_id=claim.id,
        )
        logger.info("HandoffAgent issued code for claim_id=%s", claim.id)
        return {"code": code, "qr_png_base64": qr_b64}

    @classmethod
    def redeem(cls, db: Session, code: str) -> tuple[Item, Claim, Item | None]:
        """Verify and redeem a single-use handoff code, marking linked items returned."""
        normalized = code.strip().upper()
        if not normalized:
            raise HandoffError(400, "Handoff code is required.")

        candidates = (
            db.query(Claim)
            .options(selectinload(Claim.found_item), selectinload(Claim.lost_item))
            .filter(Claim.handoff_code.isnot(None))
            .all()
        )
        normalized_bytes = normalized.encode("utf-8")
        claim: Claim | None = None
        for candidate in candidates:
            stored = (candidate.handoff_code or "").strip().upper().encode("utf-8")
            if hmac.compare_digest(stored, normalized_bytes):
                claim = candidate

        if claim is None:
            raise HandoffError(404, "Unknown handoff code.")

        if claim.status != "approved":
            raise HandoffError(409, "Claim is not approved for handoff.")

        if claim.handoff_used:
            raise HandoffError(409, "Handoff code has already been redeemed.")

        if cls._is_expired(db, claim):
            raise HandoffError(410, "Handoff code has expired after 48 hours.")

        found_item = claim.found_item or db.get(Item, claim.found_item_id)
        if found_item is None:
            raise HandoffError(404, "Found item associated with claim no longer exists.")

        claim.handoff_used = True
        found_item.status = "returned"

        lost_item: Item | None = None
        if claim.lost_item_id is not None:
            lost_item = claim.lost_item or db.get(Item, claim.lost_item_id)
            if lost_item is not None:
                lost_item.status = "returned"

        db.flush()

        log_event(
            db,
            agent="HandoffAgent",
            action="code_redeemed",
            detail={
                "found_item_status": found_item.status,
                "lost_item_returned": lost_item is not None,
            },
            item_id=found_item.id,
            claim_id=claim.id,
        )
        logger.info(
            "HandoffAgent redeemed code for claim_id=%s found_item_id=%s",
            claim.id,
            found_item.id,
        )
        return found_item, claim, lost_item
