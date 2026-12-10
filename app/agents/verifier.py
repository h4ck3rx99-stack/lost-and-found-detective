"""VerifierAgent: ownership verification question generation, grading, and anti-fraud."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.models import Claim, Item
from app.services.events import log_event
from app.services.gemini import gemini_service

logger = logging.getLogger(__name__)

_SAFE_FALLBACK_QUESTIONS: tuple[str, ...] = (
    "Describe any unique sticker, engraving, or custom mark on the item.",
    "Describe any scratches, dents, or wear in a specific spot.",
    "What accessory, attachment, or item inside helps prove it is yours?",
    "What exact name, initials, or label appears on the item?",
    "Describe the condition or color of the inner lid, case, or pocket.",
)


class VerificationError(Exception):
    """Domain validation error raised during claim creation or answer grading."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _normalize_contact(contact: str | None) -> str:
    """Normalize an email or phone contact identifier for comparison."""
    return (contact or "").strip().lower()


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize a datetime to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _private_secret_tokens(private_attrs: dict[str, Any]) -> list[str]:
    """Extract lowercase non-trivial private attribute values to prevent question leaks."""
    secrets: list[str] = []
    for value in private_attrs.values():
        if value is None:
            continue
        cleaned = str(value).strip().lower()
        if len(cleaned) >= 3:
            secrets.append(cleaned)
    return secrets


def _sanitize_questions(
    raw_questions: list[str],
    private_attrs: dict[str, Any],
) -> list[str]:
    """Deduplicate and enforce exactly 3 non-leaking verification questions."""
    secrets = _private_secret_tokens(private_attrs)
    seen_lower: set[str] = set()
    clean: list[str] = []

    for candidate in [*raw_questions, *_SAFE_FALLBACK_QUESTIONS]:
        text = str(candidate).strip()
        if not text:
            continue
        lower = text.lower()
        if lower in seen_lower:
            continue
        if any(secret in lower for secret in secrets):
            logger.warning("Filtered verification question that leaked private_attrs.")
            continue
        seen_lower.add(lower)
        clean.append(text)
        if len(clean) == 3:
            break

    return clean[:3]


def _sanitize_reasoning(reasoning: str, private_attrs: dict[str, Any], answers: list[str]) -> str:
    """Ensure grading reasoning never echoes raw private attributes or raw claimant answers."""
    text = (reasoning or "").strip()
    if not text:
        return "Verification evaluated against recorded distinguishing details."

    lower = text.lower()
    for secret in _private_secret_tokens(private_attrs):
        if secret in lower:
            return "Verification evaluated against recorded distinguishing details."
    for ans in answers:
        cleaned_ans = ans.strip().lower()
        if len(cleaned_ans) >= 4 and cleaned_ans in lower:
            return "Verification evaluated against recorded distinguishing details."
    return text


def assess_claim_risk(
    db: Session,
    claim: Claim,
    found_item: Item,
    answers: list[str] | None = None,
) -> dict[str, Any]:
    """Assess anti-fraud risk signals for a claim and return risk level + human-readable reasons."""
    reasons: list[str] = []

    other_claims = (
        db.query(Claim)
        .filter(
            Claim.found_item_id == found_item.id,
            Claim.status.in_(["pending", "approved"]),
        )
        .all()
    )
    distinct_claimants = {_normalize_contact(c.claimant_contact) for c in other_claims}
    distinct_claimants.add(_normalize_contact(claim.claimant_contact))
    if len(distinct_claimants) >= 2:
        reasons.append("multiple_claimants_on_item")

    if claim.attempts >= 2 and claim.status != "approved":
        reasons.append("repeated_failed_attempts")

    if claim.lost_item_id is None:
        reasons.append("no_linked_lost_report")

    if answers is not None:
        now = datetime.now(timezone.utc)
        created = _ensure_utc(claim.created_at) if claim.created_at else now
        if (now - created).total_seconds() < 3.0:
            reasons.append("rapid_submission")

        normalized_answers = [a.strip().lower() for a in answers]
        if any(len(a) < 2 or a in {"idk", "na", "n/a", "none", "unknown"} for a in normalized_answers):
            reasons.append("low_detail_or_evasive_answers")
        elif len(set(normalized_answers)) < len(normalized_answers):
            reasons.append("duplicate_answers_across_questions")

    if "multiple_claimants_on_item" in reasons or len(reasons) >= 3:
        risk_level = "high"
    elif reasons:
        risk_level = "medium"
    else:
        risk_level = "low"

    return {"risk_level": risk_level, "reasons": reasons}


class VerifierAgent:
    """Handles ownership claim initiation, question generation, grading, and fraud flagging."""

    @staticmethod
    def start_claim(
        db: Session,
        found_item_id: int,
        claimant_name: str,
        claimant_contact: str,
        lost_item_id: int | None = None,
    ) -> tuple[Claim, bool]:
        """Validate claim eligibility, flag multi-claimant conflicts, and generate 3 questions."""
        clean_name = claimant_name.strip()
        clean_contact = claimant_contact.strip()
        norm_contact = _normalize_contact(clean_contact)
        if not clean_name or not norm_contact:
            raise VerificationError(400, "claimant_name and claimant_contact are required.")

        found_item = db.get(Item, found_item_id)
        if found_item is None:
            raise VerificationError(404, "Found item not found.")
        if found_item.type != "found":
            raise VerificationError(400, "Claims can only be submitted against found items.")
        if found_item.status == "returned":
            raise VerificationError(409, "This item has already been returned.")

        if norm_contact == _normalize_contact(found_item.reporter_contact):
            raise VerificationError(403, "Reporter cannot claim their own found item.")

        if lost_item_id is not None:
            lost_item = db.get(Item, lost_item_id)
            if lost_item is None:
                raise VerificationError(404, "Linked lost item not found.")
            if lost_item.type != "lost":
                raise VerificationError(400, "lost_item_id must refer to a lost item.")

        existing_claims = (
            db.query(Claim)
            .filter(Claim.found_item_id == found_item_id)
            .all()
        )
        for existing in existing_claims:
            if _normalize_contact(existing.claimant_contact) == norm_contact:
                if existing.status == "locked":
                    raise VerificationError(
                        429,
                        "Claimant is locked out after exceeding maximum verification attempts.",
                    )
                if existing.status == "approved":
                    raise VerificationError(
                        409,
                        "Claimant already has an approved claim for this item.",
                    )

        active_contacts = {
            _normalize_contact(c.claimant_contact)
            for c in existing_claims
            if c.status in ("pending", "approved")
        }
        active_contacts.add(norm_contact)
        conflict_flagged = len(active_contacts) >= 2
        if conflict_flagged:
            found_item.status = "flagged"

        private_attrs = dict(found_item.private_attrs or {})
        raw_questions = gemini_service.generate_questions(
            private_attrs=private_attrs,
            category=found_item.category,
        )
        questions = _sanitize_questions(raw_questions, private_attrs)

        claim = Claim(
            found_item_id=found_item_id,
            lost_item_id=lost_item_id,
            claimant_name=clean_name,
            claimant_contact=clean_contact,
            questions=questions,
            answers=[],
            score=None,
            reasoning="",
            status="pending",
            attempts=0,
            handoff_code=None,
            handoff_used=False,
        )
        db.add(claim)
        db.flush()

        risk = assess_claim_risk(db, claim, found_item)
        log_event(
            db,
            agent="VerifierAgent",
            action="questions_generated",
            detail={
                "question_count": len(questions),
                "category": found_item.category,
                "conflict_flagged": conflict_flagged,
                "risk_level": risk["risk_level"],
                "risk_reasons": risk["reasons"],
            },
            item_id=found_item.id,
            claim_id=claim.id,
        )
        if conflict_flagged:
            log_event(
                db,
                agent="VerifierAgent",
                action="item_flagged_conflict",
                detail={
                    "distinct_claimants": len(active_contacts),
                    "reason": "multiple_claimants_on_item",
                },
                item_id=found_item.id,
                claim_id=claim.id,
            )

        logger.info(
            "VerifierAgent started claim_id=%s item_id=%s flagged=%s",
            claim.id,
            found_item.id,
            conflict_flagged,
        )
        return claim, conflict_flagged

    @staticmethod
    def grade(
        db: Session,
        claim_id: int,
        answers: list[str],
    ) -> dict[str, Any]:
        """Grade 3 verification answers, update claim status/attempts, and assess risk."""
        claim = (
            db.query(Claim)
            .options(selectinload(Claim.found_item))
            .filter(Claim.id == claim_id)
            .one_or_none()
        )
        if claim is None:
            raise VerificationError(404, "Claim not found.")

        if len(answers) != 3:
            raise VerificationError(400, "Exactly 3 answers are required.")

        if claim.status == "approved":
            raise VerificationError(409, "Claim has already been approved.")

        if claim.status == "locked" or claim.attempts >= settings.MAX_CLAIM_ATTEMPTS:
            raise VerificationError(
                429,
                "Claim is locked due to exceeding maximum verification attempts.",
            )

        found_item = claim.found_item or db.get(Item, claim.found_item_id)
        if found_item is None:
            raise VerificationError(404, "Associated found item not found.")
        if found_item.status == "returned":
            raise VerificationError(409, "This item has already been returned.")

        cleaned_answers = [str(a).strip() for a in answers]
        private_attrs = dict(found_item.private_attrs or {})

        claim.attempts += 1
        claim.answers = cleaned_answers

        grading = gemini_service.grade_answers(
            questions=list(claim.questions or []),
            answers=cleaned_answers,
            private_attrs=private_attrs,
        )
        raw_total = float(grading.get("total", 0.0))
        score = round(max(0.0, min(1.0, raw_total)), 3)
        reasoning = _sanitize_reasoning(
            str(grading.get("reasoning", "")),
            private_attrs,
            cleaned_answers,
        )

        claim.score = score
        claim.reasoning = reasoning
        attempts_left = max(0, settings.MAX_CLAIM_ATTEMPTS - claim.attempts)

        if score >= settings.VERIFY_THRESHOLD:
            claim.status = "approved"
            if found_item.status not in ("returned", "flagged"):
                found_item.status = "claim_pending"
        elif claim.attempts >= settings.MAX_CLAIM_ATTEMPTS:
            claim.status = "locked"
        else:
            claim.status = "rejected"

        risk = assess_claim_risk(db, claim, found_item, cleaned_answers)
        db.flush()

        log_event(
            db,
            agent="VerifierAgent",
            action="answers_graded",
            detail={
                "status": claim.status,
                "score": score,
                "attempts": claim.attempts,
                "attempts_left": attempts_left,
                "answer_count": len(cleaned_answers),
                "risk_level": risk["risk_level"],
                "risk_reasons": risk["reasons"],
            },
            item_id=found_item.id,
            claim_id=claim.id,
        )
        if claim.status == "locked":
            log_event(
                db,
                agent="VerifierAgent",
                action="claim_locked",
                detail={
                    "attempts": claim.attempts,
                    "score": score,
                    "risk_reasons": risk["reasons"],
                },
                item_id=found_item.id,
                claim_id=claim.id,
            )

        return {
            "claim": claim,
            "found_item": found_item,
            "status": claim.status,
            "score": score,
            "reasoning": reasoning,
            "attempts_left": attempts_left,
            "risk": risk,
        }
