"""Campus location routes (stubbed for Agent A)."""

from fastapi import APIRouter, HTTPException, status

from app.schemas import LocationOut

router = APIRouter(prefix="/api", tags=["locations"])


@router.get("/locations", response_model=list[LocationOut])
def list_locations() -> list[LocationOut]:
    """Return the 12 campus reference locations."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Not implemented yet",
    )
