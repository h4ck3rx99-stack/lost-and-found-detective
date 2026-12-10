"""Pydantic v2 request and response schemas enforcing the API contract and privacy rules."""

from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


def _to_public_image_url(public_image_path: str | None) -> str | None:
    """Convert stored public image filename or path to its `/media/public/...` URL."""
    if not public_image_path:
        return None
    if public_image_path.startswith("/media/public/"):
        return public_image_path
    filename = Path(public_image_path).name
    return f"/media/public/{filename}" if filename else None


class HealthOut(BaseModel):
    """Health check response."""

    status: str = "ok"
    mock_mode: bool
    gemini_status: Literal["live", "degraded", "mock"]
    app_name: str
    version: str


class ErrorOut(BaseModel):
    """Standard error payload."""

    detail: str


class OkOut(BaseModel):
    """Simple boolean acknowledgement payload."""

    ok: bool = True


class AuthConfigOut(BaseModel):
    """Public sign-in configuration for the frontend."""

    google_sign_in: bool
    google_client_id: str | None = None


class AuthUserOut(BaseModel):
    """The verified Google identity of the caller."""

    email: str
    name: str
    picture: str = ""


class LocationOut(BaseModel):
    """Campus location reference point."""

    name: str
    lat: float
    lng: float


class ItemPublic(BaseModel):
    """Public-safe item representation omitting private attributes, raw photo, and contact."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    type: Literal["lost", "found"]
    title: str
    description: str
    category: str
    public_attrs: dict[str, Any] = Field(default_factory=dict)
    visual_caption: str = ""
    public_image_url: str | None = None
    location_name: str
    lat: float
    lng: float
    occurred_at: datetime
    reporter_name: str
    status: str
    created_at: datetime

    @model_validator(mode="before")
    @classmethod
    def _extract_safe_fields(cls, data: Any) -> Any:
        """Copy only public-safe attributes from an ORM Item instance or dict."""
        if isinstance(data, dict):
            result = dict(data)
            if "public_image_url" not in result:
                result["public_image_url"] = _to_public_image_url(
                    result.get("public_image_path")
                )
            return result

        # ORM model path: copy strictly public-safe fields, never private/contact/embeddings.
        return {
            "id": data.id,
            "type": data.type,
            "title": data.title,
            "description": data.description,
            "category": data.category,
            "public_attrs": data.public_attrs or {},
            "visual_caption": data.visual_caption or "",
            "public_image_url": _to_public_image_url(
                getattr(data, "public_image_path", None)
            ),
            "location_name": data.location_name,
            "lat": data.lat,
            "lng": data.lng,
            "occurred_at": data.occurred_at,
            "reporter_name": data.reporter_name,
            "status": data.status,
            "created_at": data.created_at,
        }


class MatchOut(BaseModel):
    """Scored candidate match between a lost item and a found item."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    lost_item_id: int
    found_item_id: int
    total_score: float
    image_score: float
    text_score: float
    location_score: float
    time_score: float
    category_gate: bool
    explanation: str
    created_at: datetime
    lost_item: ItemPublic | None = None
    found_item: ItemPublic | None = None


class ItemReportResponse(BaseModel):
    """Response returned by POST /api/items after intake and matching."""

    item: ItemPublic
    matches: list[MatchOut] = Field(default_factory=list)


class ClaimCreateIn(BaseModel):
    """Request body to initiate an ownership claim on a found item."""

    found_item_id: int
    lost_item_id: int | None = None
    claimant_name: str | None = Field(default=None, max_length=120)
    claimant_contact: str | None = Field(default=None, max_length=120)


class ClaimCreateOut(BaseModel):
    """Response returned when starting a claim with 3 verification questions."""

    claim_id: int
    found_item_id: int
    status: str
    questions: list[str] = Field(min_length=3, max_length=3)


class ClaimAnswersIn(BaseModel):
    """Request body submitting answers to the 3 ownership verification questions."""

    answers: list[str] = Field(min_length=3, max_length=3)


class HandoffOut(BaseModel):
    """Handoff code and QR PNG base64 issued upon claim approval."""

    code: str
    qr_png_base64: str


class ClaimAnswersOut(BaseModel):
    """Verification grading outcome and optional handoff pass."""

    claim_id: int
    status: str
    score: float
    reasoning: str
    attempts_left: int
    handoff: HandoffOut | None = None


class NotificationOut(BaseModel):
    """Notification item returned to a user."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    recipient_contact: str
    item_id: int
    kind: str
    title: str
    body: str
    read: bool
    created_at: datetime


class HandoffVerifyIn(BaseModel):
    """Request body to redeem a handoff code at the security desk."""

    code: str = Field(min_length=1, max_length=32)


class HandoffVerifyOut(BaseModel):
    """Response returned after verifying and redeeming a handoff code."""

    ok: bool
    item: ItemPublic
    message: str


class AgentEventOut(BaseModel):
    """Agent execution event for the live activity timeline."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int | None = None
    claim_id: int | None = None
    agent: str
    action: str
    detail: dict[str, Any] = Field(default_factory=dict)
    duration_ms: int | None = None
    created_at: datetime


class StatsOut(BaseModel):
    """Platform-wide operational metrics."""

    lost_open: int
    found_open: int
    matches: int
    returned: int
    avg_match_score: float
    recovery_rate: float
