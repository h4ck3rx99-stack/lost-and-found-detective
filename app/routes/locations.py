"""Campus location routes."""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas import LocationOut
from app.services.geo import CAMPUS_LOCATIONS

router = APIRouter(prefix="/api", tags=["locations"])


@router.get("/locations", response_model=list[LocationOut])
def list_locations() -> list[LocationOut]:
    """Return the 12 standardized campus reference locations."""
    return [LocationOut(**spot) for spot in CAMPUS_LOCATIONS]
