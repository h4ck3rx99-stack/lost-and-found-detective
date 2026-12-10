"""SQLAlchemy 2.x ORM models for Lost & Found Detective."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utc_now() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Item(Base):
    """Reported lost or found campus item."""

    __tablename__ = "items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    type: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(
        String(64), index=True, nullable=False, default="other"
    )
    public_attrs: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    private_attrs: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    visual_caption: Mapped[str] = mapped_column(Text, nullable=False, default="")
    image_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    public_image_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    image_emb: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    text_emb: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    location_name: Mapped[str] = mapped_column(String(120), nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    reporter_name: Mapped[str] = mapped_column(String(120), nullable=False)
    reporter_contact: Mapped[str] = mapped_column(
        String(120), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), index=True, nullable=False, default="open"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    lost_matches: Mapped[list["Match"]] = relationship(
        back_populates="lost_item",
        foreign_keys="Match.lost_item_id",
        cascade="all, delete-orphan",
    )
    found_matches: Mapped[list["Match"]] = relationship(
        back_populates="found_item",
        foreign_keys="Match.found_item_id",
        cascade="all, delete-orphan",
    )
    claims_as_found: Mapped[list["Claim"]] = relationship(
        back_populates="found_item",
        foreign_keys="Claim.found_item_id",
        cascade="all, delete-orphan",
    )
    claims_as_lost: Mapped[list["Claim"]] = relationship(
        back_populates="lost_item",
        foreign_keys="Claim.lost_item_id",
    )
    notifications: Mapped[list["Notification"]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
    )
    events: Mapped[list["AgentEvent"]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
    )


class Match(Base):
    """Candidate match between a lost item and a found item."""

    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint("lost_item_id", "found_item_id", name="uq_match_lost_found"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lost_item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True, nullable=False
    )
    found_item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True, nullable=False
    )
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    image_score: Mapped[float] = mapped_column(Float, nullable=False)
    text_score: Mapped[float] = mapped_column(Float, nullable=False)
    location_score: Mapped[float] = mapped_column(Float, nullable=False)
    time_score: Mapped[float] = mapped_column(Float, nullable=False)
    category_gate: Mapped[bool] = mapped_column(Boolean, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    lost_item: Mapped[Item] = relationship(
        back_populates="lost_matches",
        foreign_keys=[lost_item_id],
    )
    found_item: Mapped[Item] = relationship(
        back_populates="found_matches",
        foreign_keys=[found_item_id],
    )


class Claim(Base):
    """Ownership verification claim submitted against a found item."""

    __tablename__ = "claims"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    found_item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True, nullable=False
    )
    lost_item_id: Mapped[int | None] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), nullable=True
    )
    claimant_name: Mapped[str] = mapped_column(String(120), nullable=False)
    claimant_contact: Mapped[str] = mapped_column(
        String(120), index=True, nullable=False
    )
    questions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    answers: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(
        String(32), index=True, nullable=False, default="pending"
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    handoff_code: Mapped[str | None] = mapped_column(
        String(32), unique=True, nullable=True
    )
    handoff_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    handoff_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    found_item: Mapped[Item] = relationship(
        back_populates="claims_as_found",
        foreign_keys=[found_item_id],
    )
    lost_item: Mapped[Item | None] = relationship(
        back_populates="claims_as_lost",
        foreign_keys=[lost_item_id],
    )
    events: Mapped[list["AgentEvent"]] = relationship(
        back_populates="claim",
        cascade="all, delete-orphan",
    )


class Notification(Base):
    """User notification triggered by agentic workflow milestones."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipient_contact: Mapped[str] = mapped_column(
        String(120), index=True, nullable=False
    )
    item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    item: Mapped[Item] = relationship(back_populates="notifications")


class AgentEvent(Base):
    """Audit and timeline event emitted by autonomous agents."""

    __tablename__ = "agent_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_id: Mapped[int | None] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True, nullable=True
    )
    claim_id: Mapped[int | None] = mapped_column(
        ForeignKey("claims.id", ondelete="CASCADE"), index=True, nullable=True
    )
    agent: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(120), nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )

    item: Mapped[Item | None] = relationship(back_populates="events")
    claim: Mapped[Claim | None] = relationship(back_populates="events")
