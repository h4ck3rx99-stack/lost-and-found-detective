"""Lost and found item reporting, browsing, search, and match routes."""

from __future__ import annotations

import inspect
import logging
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
from app.services.geo import resolve_coordinates
from app.services.images import save_item_images

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["items"])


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
    reporter_name: str = Form(...),
    reporter_contact: str = Form(...),
    image: UploadFile | None = File(None),
    db: Session = Depends(get_db),
) -> ItemReportResponse:
    """Report a lost or found item, persist media, run intake/matching, and return matches."""
    item_type = type.strip().lower()
    if item_type not in ("lost", "found"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="type must be 'lost' or 'found'.",
        )

    if not title.strip() or not description.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="title and description must not be empty.",
        )
    if not location_name.strip() or not reporter_name.strip() or not reporter_contact.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="location_name, reporter_name, and reporter_contact are required.",
        )

    if (lat is None) != (lng is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide both lat and lng, or omit both to resolve from location_name.",
        )

    try:
        resolved_lat, resolved_lng = resolve_coordinates(location_name, lat, lng)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    occurred_dt = _parse_occurred_at(occurred_at)

    image_bytes: bytes | None = None
    private_path: str | None = None
    public_path: str | None = None
    if image is not None and image.filename:
        image_bytes = await image.read()
        try:
            private_path, public_path = save_item_images(image_bytes, item_type=item_type)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

    item = Item(
        type=item_type,
        title=title.strip(),
        description=description.strip(),
        category="other",
        public_attrs={},
        private_attrs={},
        visual_caption="",
        image_path=private_path,
        public_image_path=public_path,
        image_emb=None,
        text_emb=None,
        location_name=location_name.strip(),
        lat=resolved_lat,
        lng=resolved_lng,
        occurred_at=occurred_dt,
        reporter_name=reporter_name.strip(),
        reporter_contact=reporter_contact.strip(),
        status="open",
    )
    db.add(item)
    db.flush()

    _run_orchestrator_on_item_reported(db, item, image_bytes)
    db.commit()
    db.refresh(item)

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
    db: Session = Depends(get_db),
) -> list[ItemPublic]:
    """List public-safe items with optional type, category, location, status, and search filters."""
    query = db.query(Item)

    if type and type.strip():
        norm_type = type.strip().lower()
        if norm_type not in ("lost", "found"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="type filter must be 'lost' or 'found'.",
            )
        query = query.filter(Item.type == norm_type)

    if category and category.strip():
        query = query.filter(Item.category == category.strip().lower())

    if location and location.strip():
        query = query.filter(Item.location_name.ilike(f"%{location.strip()}%"))

    if status_filter and status_filter.strip():
        query = query.filter(Item.status == status_filter.strip().lower())

    if q and q.strip():
        term = q.strip().lower()
        items = query.order_by(Item.created_at.desc(), Item.id.desc()).all()
        filtered = [
            it
            for it in items
            if term in it.title.lower()
            or term in it.description.lower()
            or term in _flatten_attr_values(it.public_attrs or {}).lower()
        ]
        return [ItemPublic.model_validate(it) for it in filtered]

    items = query.order_by(Item.created_at.desc(), Item.id.desc()).all()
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
def get_item_matches(item_id: int, db: Session = Depends(get_db)) -> list[MatchOut]:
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
        .all()
    )
    return [MatchOut.model_validate(m) for m in matches]


@router.get("/my/items", response_model=list[ItemPublic])
def list_my_items(
    contact: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> list[ItemPublic]:
    """List public-safe items reported by the specified contact identifier."""
    clean_contact = contact.strip()
    if not clean_contact:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="contact query parameter must not be empty.",
        )

    items = (
        db.query(Item)
        .filter(func.lower(Item.reporter_contact) == clean_contact.lower())
        .order_by(Item.created_at.desc(), Item.id.desc())
        .all()
    )
    return [ItemPublic.model_validate(it) for it in items]
