"""Campus location routes."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.schemas import LocationOut
from app.services.geo import CAMPUS_LOCATIONS

router = APIRouter(prefix="/api", tags=["locations"])


@router.get("/locations", response_model=list[LocationOut])
def list_locations(
    limit: int = Query(50, ge=1, le=50),
    offset: int = Query(0, ge=0),
) -> list[LocationOut]:
    """Return standardized campus reference locations with bounded pagination."""
    return [LocationOut(**spot) for spot in CAMPUS_LOCATIONS[offset : offset + limit]]
