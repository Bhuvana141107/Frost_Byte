"""Air-quality observation analysis and nearby station comparison.

Implements UTC data-age calculation, Fresh/Delayed/Stale/Unknown freshness
classification, null-safe pollutant handling, and observed-station ranking.
"""

from datetime import datetime, timezone
from decimal import Decimal
import math
from typing import Any, Dict, List, Optional, Tuple

from .distance import haversine_distance_km


FRESHNESS_RANK = {
    "Fresh": 0,
    "Delayed": 1,
    "Stale": 2,
    "Unknown": 3,
}

# Small tolerance for minor clock skew between data-collection Lambda and API Lambda.
MAX_CLOCK_SKEW_MINUTES = 5


def parse_utc_timestamp(timestamp_str: Optional[str]) -> Optional[datetime]:
    """Parse an ISO 8601 UTC timestamp string into a timezone-aware UTC datetime."""
    if not timestamp_str or not isinstance(timestamp_str, str):
        return None

    cleaned = timestamp_str.strip()
    if not cleaned:
        return None

    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"

    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError:
        return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    else:
        parsed = parsed.astimezone(timezone.utc)

    return parsed


def format_utc_timestamp(dt: Optional[datetime]) -> Optional[str]:
    """Format a datetime as ISO 8601 UTC string ending with 'Z'."""
    if dt is None:
        return None
    utc_dt = dt.astimezone(timezone.utc).replace(microsecond=0)
    return utc_dt.isoformat().replace("+00:00", "Z")


def normalize_numeric(value: Any) -> Optional[float]:
    """Convert numeric values (including DynamoDB Decimal) while preserving None.

    Never converts None or invalid values into 0.
    """
    if value is None or isinstance(value, bool):
        return None

    if isinstance(value, Decimal):
        if value.is_nan() or value.is_infinite():
            return None
        # Preserve integer representation when fractional part is zero (e.g. AQI 112).
        if value == value.to_integral_value():
            return int(value)
        return float(value)

    if isinstance(value, int):
        return value

    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return int(value) if value.is_integer() else value

    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            num = float(stripped)
        except ValueError:
            return None
        if math.isnan(num) or math.isinf(num):
            return None
        return int(num) if num.is_integer() else num

    return None


def calculate_data_age_minutes(
    timestamp_str: Optional[str],
    reference_time: Optional[datetime] = None,
) -> Optional[int]:
    """Calculate age of an observation in whole minutes relative to UTC now.

    Returns None when the timestamp is missing, unparseable, or significantly
    in the future (beyond clock-skew tolerance).
    """
    obs_dt = parse_utc_timestamp(timestamp_str)
    if obs_dt is None:
        return None

    now_utc = (reference_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
    diff_minutes = (now_utc - obs_dt).total_seconds() / 60.0

    if diff_minutes < -MAX_CLOCK_SKEW_MINUTES:
        return None

    if diff_minutes < 0:
        return 0

    return int(diff_minutes)


def classify_freshness(
    timestamp_str: Optional[str],
    reference_time: Optional[datetime] = None,
    fresh_max_minutes: int = 30,
    delayed_max_minutes: int = 120,
) -> str:
    """Classify an observation as Fresh, Delayed, Stale, or Unknown."""
    age_minutes = calculate_data_age_minutes(timestamp_str, reference_time=reference_time)
    if age_minutes is None:
        return "Unknown"

    if age_minutes <= fresh_max_minutes:
        return "Fresh"
    if age_minutes <= delayed_max_minutes:
        return "Delayed"
    return "Stale"


def analyze_station_reading(
    raw_station: Dict[str, Any],
    user_lat: Optional[float] = None,
    user_lon: Optional[float] = None,
    reference_time: Optional[datetime] = None,
    fresh_max_minutes: int = 30,
    delayed_max_minutes: int = 120,
) -> Dict[str, Any]:
    """Analyze a single observed station record into the API_CONTRACT.md shape.

    Strictly operates on observed readings (not forecast records) and preserves
    null values for missing AQI or timestamps.
    """
    station_id = str(raw_station.get("station_id") or "").strip()
    station_name = str(
        raw_station.get("station_name")
        or raw_station.get("location")
        or station_id
        or "Unknown Station"
    ).strip()

    # Preserve None for missing AQI — never substitute 0.
    aqi = normalize_numeric(raw_station.get("aqi"))

    raw_ts = raw_station.get("timestamp")
    parsed_ts = parse_utc_timestamp(raw_ts)
    normalized_ts = format_utc_timestamp(parsed_ts)

    freshness = classify_freshness(
        normalized_ts,
        reference_time=reference_time,
        fresh_max_minutes=fresh_max_minutes,
        delayed_max_minutes=delayed_max_minutes,
    )

    distance_km: Optional[float] = None
    if user_lat is not None and user_lon is not None:
        distance_km = haversine_distance_km(
            user_lat,
            user_lon,
            raw_station.get("lat"),
            raw_station.get("lon"),
        )

    return {
        "station_id": station_id,
        "station_name": station_name,
        "aqi": aqi,
        "distance_km": distance_km,
        "freshness": freshness,
        "timestamp": normalized_ts,
    }


def _station_sort_key(station: Dict[str, Any]) -> Tuple[int, int, int, float, int, float]:
    """Rank stations balancing current usability, distance, freshness, and AQI.

    Ordering priority:
    1. Current/usable readings (Fresh or Delayed) before Stale/Unknown (Rule 8).
    2. Available AQI before missing (null) AQI.
    3. Known distance before unknown (null) distance.
    4. Proximity (distance_km ascending) so a distant Fresh station never
       outranks a nearby Delayed station solely on freshness.
    5. Freshness (Fresh before Delayed) and lower AQI as tie-breakers.
    """
    freshness_rank = FRESHNESS_RANK.get(station["freshness"], 3)
    is_non_current = 0 if freshness_rank <= 1 else 1
    missing_aqi_penalty = 0 if station["aqi"] is not None else 1
    missing_distance_penalty = 0 if station["distance_km"] is not None else 1
    distance = station["distance_km"] if station["distance_km"] is not None else float("inf")
    aqi = float(station["aqi"]) if station["aqi"] is not None else float("inf")
    return (
        is_non_current,
        missing_aqi_penalty,
        missing_distance_penalty,
        distance,
        freshness_rank,
        aqi,
    )


def compare_stations(
    station_readings: List[Dict[str, Any]],
    user_lat: Optional[float] = None,
    user_lon: Optional[float] = None,
    reference_time: Optional[datetime] = None,
    fresh_max_minutes: int = 30,
    delayed_max_minutes: int = 120,
    max_radius_km: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Analyze, filter (if radius given), and compare nearby monitoring stations."""
    analyzed: List[Dict[str, Any]] = []
    for raw in station_readings:
        # Guard against accidentally mixing forecast records into observed station list.
        if raw.get("record_type") == "forecast" or (
            "predicted_aqi" in raw and "aqi" not in raw
        ):
            continue

        item = analyze_station_reading(
            raw_station=raw,
            user_lat=user_lat,
            user_lon=user_lon,
            reference_time=reference_time,
            fresh_max_minutes=fresh_max_minutes,
            delayed_max_minutes=delayed_max_minutes,
        )

        # When a radius filter is explicitly requested, exclude stations outside
        # the radius as well as stations whose distance cannot be determined.
        if max_radius_km is not None:
            if item["distance_km"] is None or item["distance_km"] > max_radius_km:
                continue

        analyzed.append(item)

    analyzed.sort(key=_station_sort_key)
    return analyzed
