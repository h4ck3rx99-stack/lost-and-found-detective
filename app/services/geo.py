"""Campus geospatial coordinates, haversine distance, and location scoring."""

from __future__ import annotations

import math

CAMPUS_CENTROID: tuple[float, float] = (12.9800, 77.6600)

CAMPUS_LOCATIONS: list[dict[str, float | str]] = [
    {"name": "Main Gate", "lat": 12.9792, "lng": 77.6584},
    {"name": "Library", "lat": 12.9804, "lng": 77.6601},
    {"name": "Central Canteen", "lat": 12.9801, "lng": 77.6596},
    {"name": "Auditorium", "lat": 12.9796, "lng": 77.6608},
    {"name": "Boys Hostel Block A", "lat": 12.9818, "lng": 77.6589},
    {"name": "Girls Hostel Block B", "lat": 12.9816, "lng": 77.6615},
    {"name": "Admin Block", "lat": 12.9794, "lng": 77.6592},
    {"name": "Computer Lab 2", "lat": 12.9807, "lng": 77.6606},
    {"name": "Sports Ground", "lat": 12.9822, "lng": 77.6604},
    {"name": "Parking Lot", "lat": 12.9786, "lng": 77.6590},
    {"name": "Cafeteria Annex", "lat": 12.9803, "lng": 77.6593},
    {"name": "Bus Stop", "lat": 12.9784, "lng": 77.6581},
]

_LOCATION_ALIASES: dict[str, str] = {
    "main library": "Library",
    "cafeteria": "Cafeteria Annex",
    "canteen": "Central Canteen",
    "academic block a": "Admin Block",
    "exam hall": "Auditorium",
    "sports complex": "Sports Ground",
    "lab": "Computer Lab 2",
    "hostel": "Boys Hostel Block A",
}


def lookup_location(location_name: str) -> tuple[float, float] | None:
    """Resolve a campus spot name or known alias to `(lat, lng)` coordinates."""
    normalized = location_name.strip().lower()
    if not normalized:
        return None

    for spot in CAMPUS_LOCATIONS:
        if str(spot["name"]).lower() == normalized:
            return float(spot["lat"]), float(spot["lng"])

    alias_target = _LOCATION_ALIASES.get(normalized)
    if alias_target:
        for spot in CAMPUS_LOCATIONS:
            if str(spot["name"]) == alias_target:
                return float(spot["lat"]), float(spot["lng"])

    if len(normalized) >= 3:
        for spot in CAMPUS_LOCATIONS:
            spot_name = str(spot["name"]).lower()
            if spot_name in normalized or normalized in spot_name:
                return float(spot["lat"]), float(spot["lng"])

    return None


def resolve_coordinates(
    location_name: str,
    lat: float | None,
    lng: float | None,
) -> tuple[float, float]:
    """Return validated explicit coordinates or resolve a known campus spot.

    Raises:
        ValueError: If only one coordinate is supplied, coordinates are out of
            WGS84 bounds, or an unknown location is given without coordinates.
    """
    if (lat is None) != (lng is None):
        raise ValueError(
            "Provide both lat and lng, or omit both to look up a campus location."
        )

    if lat is not None and lng is not None:
        lat_val = float(lat)
        lng_val = float(lng)
        if not (math.isfinite(lat_val) and math.isfinite(lng_val)):
            raise ValueError("lat and lng must be finite numbers.")
        if not (-90.0 <= lat_val <= 90.0 and -180.0 <= lng_val <= 180.0):
            raise ValueError("lat must be in [-90, 90] and lng must be in [-180, 180].")
        return lat_val, lng_val

    resolved = lookup_location(location_name)
    if resolved is not None:
        return resolved
    raise ValueError(
        f"Unknown location {location_name!r}; choose a campus spot or provide lat and lng."
    )


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 points."""
    earth_radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return earth_radius_km * c


def location_score(
    loc_name_a: str,
    lat_a: float | None,
    lng_a: float | None,
    loc_name_b: str,
    lat_b: float | None,
    lng_b: float | None,
) -> float:
    """Score proximity: 1.0 for identical location_name, else exp(-distance_km / 0.5)."""
    norm_a = loc_name_a.strip().lower()
    norm_b = loc_name_b.strip().lower()
    if norm_a and norm_a == norm_b:
        return 1.0

    coords_a = (
        (float(lat_a), float(lng_a))
        if lat_a is not None and lng_a is not None
        else lookup_location(loc_name_a)
    )
    coords_b = (
        (float(lat_b), float(lng_b))
        if lat_b is not None and lng_b is not None
        else lookup_location(loc_name_b)
    )
    if coords_a is None or coords_b is None:
        return 0.0

    distance = haversine_km(coords_a[0], coords_a[1], coords_b[0], coords_b[1])
    return float(math.exp(-distance / 0.5))
