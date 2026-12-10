"""Campus location routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.schemas import LocationOut
from app.services.geo import CAMPUS_LOCATIONS

router = APIRouter(prefix="/api", tags=["locations"])


@router.get("/locations", response_model=list[LocationOut])
def list_locations(
    limit: Annotated[int, Query(ge=1, le=50)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[LocationOut]:
    """Return standardized campus reference locations with bounded pagination."""
    return [LocationOut(**spot) for spot in CAMPUS_LOCATIONS[offset : offset + limit]]
