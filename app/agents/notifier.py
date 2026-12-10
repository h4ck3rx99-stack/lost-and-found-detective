"""NotifierAgent: extensible multi-channel notifications for workflow milestones."""

from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Claim, Item, Match, Notification
from app.services.events import log_event

logger = logging.getLogger(__name__)


class NotificationChannel(ABC):
    """Abstract delivery channel for user notifications."""

    name: str = "base"

    @abstractmethod
    def is_enabled(self) -> bool:
        """Return True if this channel is active in the current environment."""

    @abstractmethod
    def send(self, db: Session, notification: Notification) -> bool:
        """Deliver a Notification record through this channel."""


class InAppChannel(NotificationChannel):
    """Persists notifications in the SQLite `notifications` table."""

    name = "in_app"

    def is_enabled(self) -> bool:
        """In-app SQLite persistence is always enabled."""
        return True

    def send(self, db: Session, notification: Notification) -> bool:
        """Persist the Notification row in the active SQLAlchemy session."""
        db.add(notification)
        db.flush()
        return True


class EmailChannel(NotificationChannel):
    """Optional SMTP email channel stub enabled only when SMTP env vars exist."""

    name = "email"

    def is_enabled(self) -> bool:
        """Enable only when SMTP_HOST and SMTP_FROM are configured."""
        return bool(
            os.environ.get("SMTP_HOST", "").strip() and os.environ.get("SMTP_FROM", "").strip()
        )

    def send(self, db: Session, notification: Notification) -> bool:
        """Log structured SMTP dispatch when enabled (no-op stub when unconfigured)."""
        if not self.is_enabled():
            return False
        smtp_host = os.environ.get("SMTP_HOST", "").strip()
        smtp_port = os.environ.get("SMTP_PORT", "587").strip()
        logger.info(
            "EmailChannel stub dispatch host=%s port=%s kind=%s item_id=%s title=%r",
            smtp_host,
            smtp_port,
            notification.kind,
            notification.item_id,
            notification.title,
        )
        return True


class NotifierAgent:
    """Creates privacy-safe Notification records across configured delivery channels."""

    _channels: tuple[NotificationChannel, ...] = (
        InAppChannel(),
        EmailChannel(),
    )

    @classmethod
    def _dispatch(
        cls,
        db: Session,
        *,
        recipient_contact: str,
        item_id: int,
        kind: str,
        title: str,
        body: str,
        claim_id: int | None = None,
    ) -> Notification:
        """Create and send a Notification through all enabled channels."""
        notification = Notification(
            recipient_contact=recipient_contact.strip(),
            item_id=item_id,
            kind=kind,
            title=title[:200],
            body=body,
            read=False,
        )
        active_channels: list[str] = []
        for channel in cls._channels:
            if channel.is_enabled() and channel.send(db, notification):
                active_channels.append(channel.name)

        log_event(
            db,
            agent="NotifierAgent",
            action="notification_dispatched",
            detail={
                "kind": kind,
                "channels": active_channels,
            },
            item_id=item_id,
            claim_id=claim_id,
        )
        return notification

    @classmethod
    def notify_matches(
        cls,
        db: Session,
        item: Item,
        matches: list[Match],
    ) -> list[Notification]:
        """Notify both lost and found reporters for matches meeting notify threshold."""
        high_matches = [
            m for m in matches if float(m.total_score) >= settings.MATCH_NOTIFY_THRESHOLD
        ]
        if not high_matches:
            return []

        missing_ids: set[int] = set()
        for match in high_matches:
            if match.lost_item is None:
                missing_ids.add(match.lost_item_id)
            if match.found_item is None:
                missing_ids.add(match.found_item_id)
        items_by_id: dict[int, Item] = {}
        if missing_ids:
            loaded_items = db.query(Item).filter(Item.id.in_(missing_ids)).all()
            items_by_id = {it.id: it for it in loaded_items}

        created: list[Notification] = []
        for match in high_matches:
            lost_item = match.lost_item or items_by_id.get(match.lost_item_id)
            found_item = match.found_item or items_by_id.get(match.found_item_id)
            if lost_item is None or found_item is None:
                continue

            pct = round(float(match.total_score) * 100)
            if lost_item.reporter_contact:
                created.append(
                    cls._dispatch(
                        db,
                        recipient_contact=lost_item.reporter_contact,
                        item_id=found_item.id,
                        kind="match_found",
                        title=f"Potential match found ({pct}%)",
                        body=(
                            f"Found item '{found_item.title}' at {found_item.location_name} "
                            f"closely matches your lost report '{lost_item.title}'. "
                            "Start an ownership claim to verify."
                        ),
                    )
                )
            if found_item.reporter_contact:
                created.append(
                    cls._dispatch(
                        db,
                        recipient_contact=found_item.reporter_contact,
                        item_id=found_item.id,
                        kind="match_found",
                        title=f"Possible owner match ({pct}%)",
                        body=(
                            f"A lost report for '{lost_item.title}' near {lost_item.location_name} "
                            f"matches the '{found_item.title}' you reported at "
                            f"{found_item.location_name}."
                        ),
                    )
                )
        return created

    @classmethod
    def notify_claim_received(
        cls,
        db: Session,
        claim: Claim,
        found_item: Item,
    ) -> Notification:
        """Notify the finder that someone initiated an ownership verification claim."""
        return cls._dispatch(
            db,
            recipient_contact=found_item.reporter_contact,
            item_id=found_item.id,
            kind="claim_received",
            title=f"New claim received for {found_item.title}",
            body=(
                f"{claim.claimant_name} started an ownership verification claim for "
                f"'{found_item.title}' found at {found_item.location_name}."
            ),
            claim_id=claim.id,
        )

    @classmethod
    def notify_verification_passed(
        cls,
        db: Session,
        claim: Claim,
        found_item: Item,
    ) -> Notification:
        """Notify the claimant that ownership verification succeeded."""
        return cls._dispatch(
            db,
            recipient_contact=claim.claimant_contact,
            item_id=found_item.id,
            kind="verification_passed",
            title=f"Ownership verified: {found_item.title}",
            body=(
                f"Your ownership check for '{found_item.title}' at {found_item.location_name} "
                "passed. You can now view the verified item photo and pickup code."
            ),
            claim_id=claim.id,
        )

    @classmethod
    def notify_verification_failed(
        cls,
        db: Session,
        claim: Claim,
        found_item: Item,
        attempts_left: int,
    ) -> Notification:
        """Notify the claimant when verification answers fail or lock the claim."""
        if claim.status == "locked" or attempts_left <= 0:
            title = f"Claim locked for {found_item.title}"
            body = (
                f"Ownership verification for '{found_item.title}' at {found_item.location_name} "
                "did not pass after maximum attempts. Please visit the campus security desk "
                "with student ID for manual review."
            )
        else:
            title = f"Verification attempt failed for {found_item.title}"
            body = (
                f"Your answers for '{found_item.title}' at {found_item.location_name} "
                f"did not meet the threshold. You have {attempts_left} attempt(s) remaining."
            )
        return cls._dispatch(
            db,
            recipient_contact=claim.claimant_contact,
            item_id=found_item.id,
            kind="verification_failed",
            title=title,
            body=body,
            claim_id=claim.id,
        )

    @classmethod
    def notify_handoff_ready(
        cls,
        db: Session,
        claim: Claim,
        found_item: Item,
        code: str,
    ) -> list[Notification]:
        """Notify both claimant and finder that the handoff code is ready for pickup."""
        notifications: list[Notification] = []
        notifications.append(
            cls._dispatch(
                db,
                recipient_contact=claim.claimant_contact,
                item_id=found_item.id,
                kind="handoff_ready",
                title=f"Handoff code ready: {found_item.title}",
                body=(
                    f"Show handoff code {code} (valid 48h) at the security desk or pickup "
                    f"point near {found_item.location_name} to collect '{found_item.title}'."
                ),
                claim_id=claim.id,
            )
        )
        if found_item.reporter_contact:
            notifications.append(
                cls._dispatch(
                    db,
                    recipient_contact=found_item.reporter_contact,
                    item_id=found_item.id,
                    kind="handoff_ready",
                    title=f"Verified owner ready for pickup: {found_item.title}",
                    body=(
                        f"A claimant passed verification for '{found_item.title}' found at "
                        f"{found_item.location_name}. Handoff code {code} is ready for "
                        "desk verification."
                    ),
                    claim_id=claim.id,
                )
            )
        return notifications

    @classmethod
    def notify_item_returned(
        cls,
        db: Session,
        found_item: Item,
        claim: Claim,
        lost_item: Item | None = None,
    ) -> list[Notification]:
        """Notify finder, claimant, and linked lost reporter that recovery is complete."""
        notifications: list[Notification] = []
        notified_contacts: set[str] = set()

        recipients: list[str] = [
            claim.claimant_contact,
            found_item.reporter_contact,
        ]
        if lost_item is not None and lost_item.reporter_contact:
            recipients.append(lost_item.reporter_contact)

        for contact in recipients:
            norm = (contact or "").strip().lower()
            if not norm or norm in notified_contacts:
                continue
            notified_contacts.add(norm)
            notifications.append(
                cls._dispatch(
                    db,
                    recipient_contact=contact,
                    item_id=found_item.id,
                    kind="item_returned",
                    title=f"Item returned: {found_item.title}",
                    body=(
                        f"Handoff complete! '{found_item.title}' from {found_item.location_name} "
                        "has been marked as returned."
                    ),
                    claim_id=claim.id,
                )
            )
        return notifications

    @classmethod
    def notify_flagged(
        cls,
        db: Session,
        found_item: Item,
        reason: str = "Multiple claimants submitted claims for this item.",
        claim_id: int | None = None,
    ) -> list[Notification]:
        """Notify finder and security desk contact when an item is flagged for review."""
        notifications: list[Notification] = []
        desk_contact = os.environ.get("SECURITY_DESK_CONTACT", "").strip()
        targets: list[str] = []
        if found_item.reporter_contact:
            targets.append(found_item.reporter_contact)
        if desk_contact and desk_contact.lower() not in {t.lower() for t in targets}:
            targets.append(desk_contact)

        for contact in targets:
            notifications.append(
                cls._dispatch(
                    db,
                    recipient_contact=contact,
                    item_id=found_item.id,
                    kind="flagged",
                    title=f"Security desk review needed: {found_item.title}",
                    body=(
                        f"'{found_item.title}' at {found_item.location_name} was flagged "
                        f"for manual desk review: {reason}"
                    ),
                    claim_id=claim_id,
                )
            )
        return notifications
