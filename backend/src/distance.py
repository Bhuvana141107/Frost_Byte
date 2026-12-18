"""Geographic coordinate validation and Haversine distance calculation."""

import math
from typing import Any, Optional, Tuple


EARTH_RADIUS_KM = 6371.0


class InvalidLocationError(ValueError):
    """Raised when user coordinates or location parameters are invalid."""


def parse_coordinate(value: Any, name: str, min_val: float, max_val: float) -> float:
    """Validate and parse a single latitude or longitude value."""
    if value is None or isinstance(value, bool):
        raise InvalidLocationError(f"Invalid {name}: value is required.")

    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise InvalidLocationError(f"Invalid {name}: must be a numeric value.") from exc

    if math.isnan(numeric) or math.isinf(numeric):
        raise InvalidLocationError(f"Invalid {name}: must be a finite number.")

    if numeric < min_val or numeric > max_val:
        raise InvalidLocationError(
            f"Invalid {name}: {numeric} is out of range [{min_val}, {max_val}]."
        )

    return numeric


def validate_coordinates(lat: Any, lon: Any) -> Tuple[float, float]:
    """Validate a (latitude, longitude) pair and return floats."""
    parsed_lat = parse_coordinate(lat, "latitude", -90.0, 90.0)
    parsed_lon = parse_coordinate(lon, "longitude", -180.0, 180.0)
    return parsed_lat, parsed_lon


def haversine_distance_km(
    lat1: float,
    lon1: float,
    lat2: Optional[Any],
    lon2: Optional[Any],
    precision: int = 2,
) -> Optional[float]:
    """Calculate great-circle distance in kilometers using the Haversine formula.

    Returns None if the station coordinates (lat2, lon2) are missing or invalid,
    preserving null instead of substituting 0.
    """
    user_lat, user_lon = validate_coordinates(lat1, lon1)

    if lat2 is None or lon2 is None:
        return None

    try:
        station_lat, station_lon = validate_coordinates(lat2, lon2)
    except InvalidLocationError:
        return None

    # Convert decimal degrees to radians
    phi1 = math.radians(user_lat)
    phi2 = math.radians(station_lat)
    delta_phi = math.radians(station_lat - user_lat)
    delta_lambda = math.radians(station_lon - user_lon)

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    # Clamp 'a' to [0, 1] to guard against floating-point rounding slightly above 1.0
    a = min(1.0, max(0.0, a))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

    return round(EARTH_RADIUS_KM * c, precision)
