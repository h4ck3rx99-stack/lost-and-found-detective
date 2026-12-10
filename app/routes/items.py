"""Lost and found item routes (stubbed for Agent A)."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import ItemPublic, ItemReportResponse, MatchOut

router = APIRouter(prefix="/api", tags=["items"])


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
    """Report a lost or found item and run the intake/matching pipeline."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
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
    """List public-safe item records filtered by metadata and search query."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )


@router.get("/items/{item_id}", response_model=ItemPublic)
def get_item(item_id: int, db: Session = Depends(get_db)) -> ItemPublic:
    """Retrieve a single public-safe item by ID."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )


@router.get("/items/{item_id}/matches", response_model=list[MatchOut])
def get_item_matches(item_id: int, db: Session = Depends(get_db)) -> list[MatchOut]:
    """Retrieve candidate matches for an item ordered by score descending."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )


@router.get("/my/items", response_model=list[ItemPublic])
def list_my_items(
    contact: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> list[ItemPublic]:
    """List items reported by a given contact identifier."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )
