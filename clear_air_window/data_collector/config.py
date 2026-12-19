import json
import os
from pathlib import Path

from .validation import validate_coordinates

DEFAULT_AWS_REGION = "ap-southeast-2"
DEFAULT_READINGS_TABLE = "AirQualityReadings"
DEFAULT_FORECASTS_TABLE = "AirQualityForecasts"
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_FORECAST_HOURS = 12
DEFAULT_REQUEST_TIMEOUT_SECONDS = 25

# Canonical location IDs and primary station IDs agreed with the frontend.
CANONICAL_LOCATIONS = {
    "loc-northridge": {
        "location_name": "Northridge Valley",
        "station_id": "st-nr-01",
    },
    "loc-harborfront": {
        "location_name": "Harborfront District",
        "station_id": "st-hf-01",
    },
    "loc-cedarwood": {
        "location_name": "Cedarwood Heights",
        "station_id": "st-cw-01",
    },
    "loc-civic": {
        "location_name": "Metro Civic Center",
        "station_id": "st-mc-01",
    },
    "loc-pinecrest": {
        "location_name": "Pinecrest Basin",
        "station_id": "st-pb-01",
    },
}

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _parse_positive_int(raw_value, default, name):
    if raw_value is None or str(raw_value).strip() == "":
        return default
    try:
        parsed = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer, got {raw_value!r}") from exc
    if parsed <= 0:
        raise ValueError(f"{name} must be a positive integer, got {parsed}")
    return parsed


def load_settings():
    """Load runtime configuration from environment variables."""
    region = os.getenv("AWS_REGION", DEFAULT_AWS_REGION).strip() or DEFAULT_AWS_REGION
    readings_table = (
        os.getenv("DYNAMODB_READINGS_TABLE")
        or os.getenv("OBSERVATIONS_TABLE")
        or DEFAULT_READINGS_TABLE
    ).strip() or DEFAULT_READINGS_TABLE
    forecasts_table = (
        os.getenv("DYNAMODB_FORECASTS_TABLE")
        or os.getenv("FORECASTS_TABLE")
        or DEFAULT_FORECASTS_TABLE
    ).strip() or DEFAULT_FORECASTS_TABLE
    log_level = (os.getenv("LOG_LEVEL") or DEFAULT_LOG_LEVEL).strip().upper() or DEFAULT_LOG_LEVEL
    forecast_hours = _parse_positive_int(
        os.getenv("FORECAST_HOURS"), DEFAULT_FORECAST_HOURS, "FORECAST_HOURS"
    )
    timeout_seconds = _parse_positive_int(
        os.getenv("REQUEST_TIMEOUT_SECONDS"),
        DEFAULT_REQUEST_TIMEOUT_SECONDS,
        "REQUEST_TIMEOUT_SECONDS",
    )
    locations_file = os.getenv("LOCATIONS_FILE")

    return {
        "aws_region": region,
        "readings_table": readings_table,
        "forecasts_table": forecasts_table,
        "log_level": log_level,
        "forecast_hours": forecast_hours,
        "request_timeout_seconds": timeout_seconds,
        "locations_file": locations_file,
    }


def _validate_openaq_location_id(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("openaq_location_id must be a positive integer or numeric string, not bool")
    if isinstance(value, int):
        if value <= 0:
            raise ValueError(f"openaq_location_id must be positive, got {value}")
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if not text.isdigit() or int(text) <= 0:
            raise ValueError(f"openaq_location_id must be a positive numeric ID, got {value!r}")
        return int(text)
    raise ValueError(f"openaq_location_id must be an int, numeric string, or null, got {type(value).__name__}")


def validate_location_entry(item):
    """Validate and normalize a single location configuration entry."""
    if not isinstance(item, dict):
        raise ValueError("Each location entry must be a JSON object")

    for field in ("location_id", "station_id", "location_name"):
        val = item.get(field)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"Each location needs a non-empty string '{field}'")

    location_id = item["location_id"].strip()
    station_id = item["station_id"].strip()
    location_name = item["location_name"].strip()
    station_name = (item.get("station_name") or location_name).strip()

    if location_id == station_id:
        raise ValueError(
            f"location_id and station_id must be separate identifiers (both were {location_id!r})"
        )

    canonical = CANONICAL_LOCATIONS.get(location_id)
    if canonical is not None and station_id != canonical["station_id"]:
        raise ValueError(
            f"Location {location_id!r} must use canonical primary station_id "
            f"{canonical['station_id']!r}, got {station_id!r}"
        )

    lat, lon = validate_coordinates(item.get("lat"), item.get("lon"), allow_none=True)
    openaq_location_id = _validate_openaq_location_id(item.get("openaq_location_id"))

    configured_flag = item.get("configured")
    if configured_flag is None:
        configured = openaq_location_id is not None or (lat is not None and lon is not None)
    elif isinstance(configured_flag, bool):
        configured = configured_flag
    else:
        raise ValueError("'configured' must be a boolean when provided")

    return {
        "location_id": location_id,
        "station_id": station_id,
        "location_name": location_name,
        "station_name": station_name,
        "lat": lat,
        "lon": lon,
        "external_source": item.get("external_source", "openaq_v3"),
        "openaq_location_id": openaq_location_id,
        "configured": configured,
    }


def is_observation_configured(location):
    """Return True if a location has a verified external OpenAQ v3 mapping."""
    return bool(location.get("openaq_location_id") is not None)


def is_forecast_configured(location):
    """Return True if a location has verified coordinates for forecast queries."""
    return location.get("lat") is not None and location.get("lon") is not None


def _resolve_config_path(path=None):
    raw_path = path or os.getenv("LOCATIONS_FILE")
    if raw_path:
        return Path(raw_path)
    cwd_default = Path("config/locations.json")
    if cwd_default.exists():
        return cwd_default
    return _PROJECT_ROOT / "config" / "locations.json"


def load_locations(path=None):
    """Load and validate location entries from JSON configuration."""
    config_path = _resolve_config_path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Locations configuration not found: {config_path}")

    data = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Locations configuration root must be a JSON object")

    raw_locations = data.get("locations", [])
    if not isinstance(raw_locations, list):
        raise ValueError("'locations' must be a JSON array")

    validated = []
    seen_location_ids = set()
    seen_station_ids = set()
    for item in raw_locations:
        entry = validate_location_entry(item)
        if entry["location_id"] in seen_location_ids:
            raise ValueError(f"Duplicate location_id in configuration: {entry['location_id']!r}")
        if entry["station_id"] in seen_station_ids:
            raise ValueError(f"Duplicate station_id in configuration: {entry['station_id']!r}")
        seen_location_ids.add(entry["location_id"])
        seen_station_ids.add(entry["station_id"])
        validated.append(entry)

    return validated
