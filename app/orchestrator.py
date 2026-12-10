"""Central agentic workflow orchestrator for Lost & Found Detective.

Sequences all autonomous agents in one place with timing instrumentation and
graceful error isolation:

    1. Item Reported Flow (on_item_reported)
       [Item Saved] -> IntakeAgent.process
                    -> MatcherAgent.find_matches
                    -> NotifierAgent.notify_matches (score >= 0.65)

    2. Claim Started Flow (on_claim_started)
       [Claim Request] -> VerifierAgent.start_claim (3 questions, conflict check)
                       -> NotifierAgent.notify_claim_received (to finder)
                       -> NotifierAgent.notify_flagged (if >= 2 claimants)

    3. Answers Submitted Flow (on_answers_submitted)
       [3 Answers] -> VerifierAgent.grade
                   +-- approved (>= 0.70) -> HandoffAgent.issue (6-char code + QR)
                   |                      -> NotifierAgent.notify_verification_passed
                   |                      -> NotifierAgent.notify_handoff_ready (both)
                   +-- rejected / locked  -> NotifierAgent.notify_verification_failed

    4. Handoff Verified Flow (on_handoff_verified)
       [Code at Desk] -> HandoffAgent.redeem (single-use, <= 48h, items -> returned)
                      -> NotifierAgent.notify_item_returned (finder + owner)
"""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agents.handoff import HandoffAgent, HandoffError
from app.agents.intake import IntakeAgent
from app.agents.matcher import MatcherAgent
from app.agents.notifier import NotifierAgent
from app.agents.verifier import VerificationError, VerifierAgent
from app.models import Claim, Item, Match
from app.services.events import log_event, timed

logger = logging.getLogger(__name__)


def _log_step_error(
    db: Session,
    *,
    agent: str,
    step: str,
    exc: Exception,
    item_id: int | None = None,
    claim_id: int | None = None,
) -> None:
    """Safely record an 'error' AgentEvent without crashing the workflow."""
    try:
        if not db.is_active:
            db.rollback()
        log_event(
            db,
            agent=agent,
            action="error",
            detail={
                "step": step,
                "error_type": type(exc).__name__,
                "message": str(exc)[:240],
            },
            item_id=item_id,
            claim_id=claim_id,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Failed to log error AgentEvent for %s (%s)", agent, step)


class Orchestrator:
    """Coordinates multi-agent workflows and records timed AgentEvents."""

    @staticmethod
    def on_item_reported(
        db: Session,
        item: Item,
        image_bytes: bytes | None = None,
    ) -> list[Match]:
        """Run IntakeAgent -> MatcherAgent -> NotifierAgent for a newly reported item."""
        with timed("Orchestrator", "on_item_reported", db=db, item_id=item.id) as flow_ctx:
            try:
                with timed("Orchestrator", "step_intake", db=db, item_id=item.id) as ctx:
                    try:
                        IntakeAgent.process(db, item, image_bytes=image_bytes)
                    except Exception as exc:  # noqa: BLE001
                        ctx["skip_log"] = True
                        logger.exception("IntakeAgent failed for item_id=%s", item.id)
                        _log_step_error(
                            db,
                            agent="IntakeAgent",
                            step="process",
                            exc=exc,
                            item_id=item.id,
                        )

                matches: list[Match] = []
                with timed("Orchestrator", "step_matching", db=db, item_id=item.id) as ctx:
                    try:
                        matches = MatcherAgent.find_matches(db, item)
                        ctx["detail"] = {"match_count": len(matches)}
                    except Exception as exc:  # noqa: BLE001
                        ctx["skip_log"] = True
                        logger.exception("MatcherAgent failed for item_id=%s", item.id)
                        _log_step_error(
                            db,
                            agent="MatcherAgent",
                            step="find_matches",
                            exc=exc,
                            item_id=item.id,
                        )

                with timed("Orchestrator", "step_notify_matches", db=db, item_id=item.id) as ctx:
                    try:
                        sent = NotifierAgent.notify_matches(db, item, matches)
                        ctx["detail"] = {"notifications_sent": len(sent)}
                    except Exception as exc:  # noqa: BLE001
                        ctx["skip_log"] = True
                        logger.exception(
                            "NotifierAgent.notify_matches failed for item_id=%s", item.id
                        )
                        _log_step_error(
                            db,
                            agent="NotifierAgent",
                            step="notify_matches",
                            exc=exc,
                            item_id=item.id,
                        )

                flow_ctx["detail"] = {"matches_found": len(matches)}
                db.commit()
                return matches
            except SQLAlchemyError as exc:
                flow_ctx["skip_log"] = True
                logger.exception("Database error in on_item_reported for item_id=%s", item.id)
                _log_step_error(
                    db,
                    agent="Orchestrator",
                    step="on_item_reported",
                    exc=exc,
                    item_id=item.id,
                )
                return []

    @staticmethod
    def on_claim_started(
        db: Session,
        found_item_id: int,
        claimant_name: str,
        claimant_contact: str,
        lost_item_id: int | None = None,
    ) -> Claim:
        """Run VerifierAgent.start_claim -> NotifierAgent(claim_received / flagged)."""
        with timed(
            "Orchestrator", "on_claim_started", db=db, item_id=found_item_id
        ) as flow_ctx:
            with timed(
                "Orchestrator", "step_start_claim", db=db, item_id=found_item_id
            ) as ctx:
                try:
                    claim, conflict_flagged = VerifierAgent.start_claim(
                        db=db,
                        found_item_id=found_item_id,
                        claimant_name=claimant_name,
                        claimant_contact=claimant_contact,
                        lost_item_id=lost_item_id,
                    )
                    ctx["claim_id"] = claim.id
                    flow_ctx["claim_id"] = claim.id
                except VerificationError as exc:
                    ctx["skip_log"] = True
                    flow_ctx["skip_log"] = True
                    _log_step_error(
                        db,
                        agent="VerifierAgent",
                        step="start_claim",
                        exc=exc,
                        item_id=found_item_id,
                    )
                    db.commit()
                    raise

            found_item = db.get(Item, found_item_id)
            if found_item is not None:
                with timed(
                    "Orchestrator",
                    "step_notify_claim",
                    db=db,
                    item_id=found_item.id,
                    claim_id=claim.id,
                ) as ctx:
                    try:
                        NotifierAgent.notify_claim_received(db, claim, found_item)
                        if conflict_flagged:
                            NotifierAgent.notify_flagged(
                                db,
                                found_item,
                                reason="Multiple claimants submitted claims for this item.",
                                claim_id=claim.id,
                            )
                        ctx["detail"] = {"conflict_flagged": conflict_flagged}
                    except Exception as exc:  # noqa: BLE001
                        ctx["skip_log"] = True
                        logger.exception(
                            "NotifierAgent failed in on_claim_started claim_id=%s",
                            claim.id,
                        )
                        _log_step_error(
                            db,
                            agent="NotifierAgent",
                            step="notify_claim_received",
                            exc=exc,
                            item_id=found_item.id,
                            claim_id=claim.id,
                        )

            flow_ctx["detail"] = {"conflict_flagged": conflict_flagged}
            db.commit()
            db.refresh(claim)
            return claim

    @staticmethod
    def on_answers_submitted(
        db: Session,
        claim_id: int,
        answers: list[str],
    ) -> dict[str, Any]:
        """Run VerifierAgent.grade -> HandoffAgent.issue (if approved) -> NotifierAgent."""
        with timed(
            "Orchestrator", "on_answers_submitted", db=db, claim_id=claim_id
        ) as flow_ctx:
            with timed(
                "Orchestrator", "step_grade_answers", db=db, claim_id=claim_id
            ) as ctx:
                try:
                    grade_result = VerifierAgent.grade(db, claim_id=claim_id, answers=answers)
                except VerificationError as exc:
                    ctx["skip_log"] = True
                    flow_ctx["skip_log"] = True
                    _log_step_error(
                        db,
                        agent="VerifierAgent",
                        step="grade",
                        exc=exc,
                        claim_id=claim_id,
                    )
                    db.commit()
                    raise

            claim: Claim = grade_result["claim"]
            found_item: Item = grade_result["found_item"]
            flow_ctx["item_id"] = found_item.id
            ctx["item_id"] = found_item.id

            handoff_data: dict[str, str] | None = None
            if grade_result["status"] == "approved":
                with timed(
                    "Orchestrator",
                    "step_issue_handoff",
                    db=db,
                    item_id=found_item.id,
                    claim_id=claim.id,
                ) as h_ctx:
                    try:
                        handoff_data = HandoffAgent.issue(db, claim)
                    except (HandoffError, Exception) as exc:  # noqa: BLE001
                        h_ctx["skip_log"] = True
                        logger.exception(
                            "HandoffAgent.issue failed for claim_id=%s", claim.id
                        )
                        _log_step_error(
                            db,
                            agent="HandoffAgent",
                            step="issue",
                            exc=exc,
                            item_id=found_item.id,
                            claim_id=claim.id,
                        )

                with timed(
                    "Orchestrator",
                    "step_notify_approved",
                    db=db,
                    item_id=found_item.id,
                    claim_id=claim.id,
                ) as n_ctx:
                    try:
                        NotifierAgent.notify_verification_passed(db, claim, found_item)
                        if handoff_data is not None:
                            NotifierAgent.notify_handoff_ready(
                                db, claim, found_item, handoff_data["code"]
                            )
                    except Exception as exc:  # noqa: BLE001
                        n_ctx["skip_log"] = True
                        logger.exception(
                            "NotifierAgent failed on approval for claim_id=%s", claim.id
                        )
                        _log_step_error(
                            db,
                            agent="NotifierAgent",
                            step="notify_handoff_ready",
                            exc=exc,
                            item_id=found_item.id,
                            claim_id=claim.id,
                        )
            else:
                with timed(
                    "Orchestrator",
                    "step_notify_failed",
                    db=db,
                    item_id=found_item.id,
                    claim_id=claim.id,
                ) as n_ctx:
                    try:
                        NotifierAgent.notify_verification_failed(
                            db, claim, found_item, grade_result["attempts_left"]
                        )
                    except Exception as exc:  # noqa: BLE001
                        n_ctx["skip_log"] = True
                        logger.exception(
                            "NotifierAgent failed on rejection for claim_id=%s", claim.id
                        )
                        _log_step_error(
                            db,
                            agent="NotifierAgent",
                            step="notify_verification_failed",
                            exc=exc,
                            item_id=found_item.id,
                            claim_id=claim.id,
                        )

            flow_ctx["detail"] = {
                "status": grade_result["status"],
                "score": grade_result["score"],
                "handoff_issued": handoff_data is not None,
            }
            db.commit()

            return {
                "claim_id": claim.id,
                "status": grade_result["status"],
                "score": grade_result["score"],
                "reasoning": grade_result["reasoning"],
                "attempts_left": grade_result["attempts_left"],
                "handoff": handoff_data,
            }

    @staticmethod
    def on_handoff_verified(db: Session, code: str) -> dict[str, Any]:
        """Run HandoffAgent.redeem -> NotifierAgent(item_returned)."""
        with timed("Orchestrator", "on_handoff_verified", db=db) as flow_ctx:
            with timed("Orchestrator", "step_redeem_handoff", db=db) as ctx:
                try:
                    found_item, claim, lost_item = HandoffAgent.redeem(db, code)
                    ctx["item_id"] = found_item.id
                    ctx["claim_id"] = claim.id
                    flow_ctx["item_id"] = found_item.id
                    flow_ctx["claim_id"] = claim.id
                except HandoffError as exc:
                    ctx["skip_log"] = True
                    flow_ctx["skip_log"] = True
                    _log_step_error(
                        db,
                        agent="HandoffAgent",
                        step="redeem",
                        exc=exc,
                    )
                    db.commit()
                    raise

            with timed(
                "Orchestrator",
                "step_notify_returned",
                db=db,
                item_id=found_item.id,
                claim_id=claim.id,
            ) as n_ctx:
                try:
                    NotifierAgent.notify_item_returned(db, found_item, claim, lost_item)
                except Exception as exc:  # noqa: BLE001
                    n_ctx["skip_log"] = True
                    logger.exception(
                        "NotifierAgent.notify_item_returned failed for claim_id=%s",
                        claim.id,
                    )
                    _log_step_error(
                        db,
                        agent="NotifierAgent",
                        step="notify_item_returned",
                        exc=exc,
                        item_id=found_item.id,
                        claim_id=claim.id,
                    )

            db.commit()
            db.refresh(found_item)
            return {
                "ok": True,
                "item": found_item,
                "message": "Handoff verified. Item marked as returned.",
            }


def on_item_reported(
    db: Session,
    item: Item,
    image_bytes: bytes | None = None,
) -> list[Match]:
    """Module-level helper delegating to `Orchestrator.on_item_reported`."""
    return Orchestrator.on_item_reported(db, item, image_bytes=image_bytes)


def on_claim_started(
    db: Session,
    found_item_id: int,
    claimant_name: str,
    claimant_contact: str,
    lost_item_id: int | None = None,
) -> Claim:
    """Module-level helper delegating to `Orchestrator.on_claim_started`."""
    return Orchestrator.on_claim_started(
        db,
        found_item_id=found_item_id,
        claimant_name=claimant_name,
        claimant_contact=claimant_contact,
        lost_item_id=lost_item_id,
    )


def on_answers_submitted(
    db: Session,
    claim_id: int,
    answers: list[str],
) -> dict[str, Any]:
    """Module-level helper delegating to `Orchestrator.on_answers_submitted`."""
    return Orchestrator.on_answers_submitted(db, claim_id=claim_id, answers=answers)


def on_handoff_verified(db: Session, code: str) -> dict[str, Any]:
    """Module-level helper delegating to `Orchestrator.on_handoff_verified`."""
    return Orchestrator.on_handoff_verified(db, code=code)
