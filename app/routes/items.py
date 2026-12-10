"""Lost and found item reporting, browsing, search, and match routes."""

from __future__ import annotations

import inspect
from datetime import datetime, timezone
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.agents.intake import IntakeAgent
from app.agents.matcher import MatcherAgent
from app.db import get_db
from app.models import Item, Match
from app.schemas import ItemPublic, ItemReportResponse, MatchOut
from app.services.auth import GoogleUser, current_google_user, resolve_identity
from app.services.gemini import get_structured_logger, sanitize_plain_text
from app.services.geo import resolve_coordinates
from app.services.images import save_item_images

logger = get_structured_logger(__name__, default_agent="ItemsRoute")

router = APIRouter(prefix="/api", tags=["items"])

TITLE_MAX_LEN = 200
DESCRIPTION_MAX_LEN = 2000
LOCATION_MAX_LEN = 120
NAME_MAX_LEN = 120
CONTACT_MAX_LEN = 120
QUERY_MAX_LEN = 200
MAX_PAGE_LIMIT = 50


def _sanitize_input(
    raw_value: str,
    *,
    field_name: str,
    max_len: int,
    required: bool = True,
) -> str:
    """Strip HTML/control markup and enforce length limits on user text inputs."""
    cleaned = sanitize_plain_text(raw_value, max_len=max_len + 1)
    if len(cleaned) > max_len:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} must be at most {max_len} characters.",
        )
    if required and not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} must not be empty.",
        )
    return cleaned


def _flatten_attr_values(value: Any) -> str:
    """Flatten public_attrs values (excluding dict keys) for safe substring search."""
    if value is None:
        return ""
    if isinstance(value, dict):
        return " ".join(_flatten_attr_values(v) for v in value.values())
    if isinstance(value, (list, tuple, set)):
        return " ".join(_flatten_attr_values(v) for v in value)
    return str(value)


def _parse_occurred_at(raw_value: str) -> datetime:
    """Parse ISO-8601 timestamp string into timezone-aware UTC datetime."""
    cleaned = raw_value.strip()
    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="occurred_at is required.",
        )
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid occurred_at ISO-8601 timestamp: {raw_value!r}",
        ) from exc

    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _run_orchestrator_on_item_reported(
    db: Session,
    item: Item,
    image_bytes: bytes | None,
) -> list[Match]:
    """Invoke Agent B's Orchestrator.on_item_reported, or fall back cleanly if absent."""
    try:
        from app import orchestrator as orch_mod
    except ImportError:
        logger.debug(
            "app.orchestrator not yet present; running IntakeAgent + MatcherAgent fallback."
        )
        IntakeAgent.process(db, item, image_bytes=image_bytes)
        matches = MatcherAgent.find_matches(db, item)
        db.commit()
        return matches

    orch_cls = getattr(orch_mod, "Orchestrator", None)
    if orch_cls is not None and hasattr(orch_cls, "on_item_reported"):
        raw_attr = inspect.getattr_static(orch_cls, "on_item_reported")
        if isinstance(raw_attr, (staticmethod, classmethod)):
            return list(orch_cls.on_item_reported(db, item) or [])
        sig = inspect.signature(orch_cls.__init__)
        params = [p for p in sig.parameters.values() if p.name != "self"]
        if params:
            return list(orch_cls(db).on_item_reported(item) or [])
        return list(orch_cls().on_item_reported(db, item) or [])

    if hasattr(orch_mod, "on_item_reported"):
        return list(orch_mod.on_item_reported(db, item) or [])

    IntakeAgent.process(db, item, image_bytes=image_bytes)
    matches = MatcherAgent.find_matches(db, item)
    db.commit()
    return matches


@router.post("/items", response_model=ItemReportResponse, status_code=status.HTTP_201_CREATED)
async def report_item(
    type: str = Form(...),
    title: str = Form(...),
    description: str = Form(...),
    location_name: str = Form(...),
    lat: float | None = Form(None),
    lng: float | None = Form(None),
    occurred_at: str = Form(...),
    image: UploadFile = File(..., description="Required photo of the item (JPEG/PNG/WEBP)."),
    reporter_name: str | None = Form(None),
    reporter_contact: str | None = Form(None),
    db: Session = Depends(get_db),
    user: GoogleUser | None = Depends(current_google_user),
) -> ItemReportResponse:
    """Report a lost or found item, persist media, run intake/matching, and return matches.

    With Google Sign-In enabled the reporter identity comes from the verified token.
    """
    reporter_name, reporter_contact = resolve_identity(user, reporter_name, reporter_contact)
    item_type = _sanitize_input(type, field_name="type", max_len=16).lower()
    if item_type not in ("lost", "found"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="type must be 'lost' or 'found'.",
        )

    clean_title = _sanitize_input(title, field_name="title", max_len=TITLE_MAX_LEN)
    clean_description = _sanitize_input(
        description, field_name="description", max_len=DESCRIPTION_MAX_LEN
    )
    clean_location = _sanitize_input(
        location_name, field_name="location_name", max_len=LOCATION_MAX_LEN
    )
    clean_reporter_name = _sanitize_input(
        reporter_name, field_name="reporter_name", max_len=NAME_MAX_LEN
    )
    clean_reporter_contact = _sanitize_input(
        reporter_contact, field_name="reporter_contact", max_len=CONTACT_MAX_LEN
    )

    if (lat is None) != (lng is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide both lat and lng, or omit both to resolve from location_name.",
        )

    try:
        resolved_lat, resolved_lng = resolve_coordinates(clean_location, lat, lng)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    occurred_dt = _parse_occurred_at(occurred_at)

    image_bytes = await image.read()
    if not image_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A photo of the item is required.",
        )
    try:
        private_path, public_path = save_item_images(image_bytes, item_type=item_type)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    item = Item(
        type=item_type,
        title=clean_title,
        description=clean_description,
        category="other",
        public_attrs={},
        private_attrs={},
        visual_caption="",
        image_path=private_path,
        public_image_path=public_path,
        image_emb=None,
        text_emb=None,
        location_name=clean_location,
        lat=resolved_lat,
        lng=resolved_lng,
        occurred_at=occurred_dt,
        reporter_name=clean_reporter_name,
        reporter_contact=clean_reporter_contact,
        status="open",
    )
    db.add(item)
    db.flush()

    _run_orchestrator_on_item_reported(db, item, image_bytes)
    db.commit()
    db.refresh(item)

    logger.info(
        "Item reported type=%s category=%s status=%s",
        item.type,
        item.category,
        item.status,
        extra={"agent": "ItemsRoute", "item_id": item.id},
    )

    match_filter = (
        Match.lost_item_id == item.id if item.type == "lost" else Match.found_item_id == item.id
    )
    matches = (
        db.query(Match)
        .options(joinedload(Match.lost_item), joinedload(Match.found_item))
        .filter(match_filter)
        .order_by(Match.total_score.desc())
        .all()
    )

    return ItemReportResponse(
        item=ItemPublic.model_validate(item),
        matches=[MatchOut.model_validate(m) for m in matches],
    )


@router.get("/items", response_model=list[ItemPublic])
def list_items(
    type: str | None = Query(None),
    category: str | None = Query(None),
    location: str | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    q: str | None = Query(None),
    limit: int = Query(MAX_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> list[ItemPublic]:
    """List public-safe items with filtering, sanitized search, and pagination."""
    query = db.query(Item)

    if type and type.strip():
        norm_type = _sanitize_input(type, field_name="type", max_len=16).lower()
        if norm_type not in ("lost", "found"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="type filter must be 'lost' or 'found'.",
            )
        query = query.filter(Item.type == norm_type)

    if category and category.strip():
        clean_cat = _sanitize_input(
            category, field_name="category", max_len=64, required=False
        ).lower()
        if clean_cat:
            query = query.filter(Item.category == clean_cat)

    if location and location.strip():
        clean_loc = _sanitize_input(
            location, field_name="location", max_len=LOCATION_MAX_LEN, required=False
        )
        if clean_loc:
            query = query.filter(Item.location_name.ilike(f"%{clean_loc}%"))

    if status_filter and status_filter.strip():
        clean_status = _sanitize_input(
            status_filter, field_name="status", max_len=32, required=False
        ).lower()
        if clean_status:
            query = query.filter(Item.status == clean_status)

    if q and q.strip():
        term = _sanitize_input(q, field_name="q", max_len=QUERY_MAX_LEN, required=False).lower()
        if term:
            items = query.order_by(Item.created_at.desc(), Item.id.desc()).all()
            filtered = [
                it
                for it in items
                if term in it.title.lower()
                or term in it.description.lower()
                or term in _flatten_attr_values(it.public_attrs or {}).lower()
            ]
            paged = filtered[offset : offset + limit]
            return [ItemPublic.model_validate(it) for it in paged]

    items = (
        query.order_by(Item.created_at.desc(), Item.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [ItemPublic.model_validate(it) for it in items]


@router.get("/items/{item_id}", response_model=ItemPublic)
def get_item(item_id: int, db: Session = Depends(get_db)) -> ItemPublic:
    """Retrieve a single public-safe item by ID."""
    item = db.query(Item).filter(Item.id == item_id).one_or_none()
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )
    return ItemPublic.model_validate(item)


@router.get("/items/{item_id}/matches", response_model=list[MatchOut])
def get_item_matches(
    item_id: int,
    limit: int = Query(MAX_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
) -> list[MatchOut]:
    """Retrieve candidate matches for an item ordered by total_score descending."""
    item = db.query(Item).filter(Item.id == item_id).one_or_none()
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Item not found",
        )

    matches = (
        db.query(Match)
        .options(joinedload(Match.lost_item), joinedload(Match.found_item))
        .filter(or_(Match.lost_item_id == item_id, Match.found_item_id == item_id))
        .order_by(Match.total_score.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [MatchOut.model_validate(m) for m in matches]


@router.get("/my/items", response_model=list[ItemPublic])
def list_my_items(
    contact: str | None = Query(None, max_length=CONTACT_MAX_LEN),
    limit: int = Query(MAX_PAGE_LIMIT, ge=1, le=MAX_PAGE_LIMIT),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: GoogleUser | None = Depends(current_google_user),
) -> list[ItemPublic]:
    """List the caller's own items (the signed-in Google email, else the `contact` query)."""
    clean_contact = (
        user.email
        if user is not None
        else _sanitize_input(contact or "", field_name="contact", max_len=CONTACT_MAX_LEN)
    )

    items = (
        db.query(Item)
        .filter(func.lower(Item.reporter_contact) == clean_contact.lower())
        .order_by(Item.created_at.desc(), Item.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [ItemPublic.model_validate(it) for it in items]
