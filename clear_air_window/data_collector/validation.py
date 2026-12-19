import logging
import math

from .time_utils import normalize_utc

logger = logging.getLogger(__name__)


def is_finite_number(value):
    """Return True if value is an int or float (excluding bool) and finite."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)


def validate_coordinates(lat, lon, allow_none=False):
    """Validate geographic coordinates.

    Returns a (lat, lon) tuple as floats (or (None, None) when allow_none is
    True and both values are None). Raises ValueError for invalid values.
    """
    if lat is None and lon is None:
        if allow_none:
            return None, None
        raise ValueError("lat and lon are required")

    if (lat is None) != (lon is None):
        raise ValueError("lat and lon must both be provided or both be null")

    if not is_finite_number(lat) or not is_finite_number(lon):
        raise ValueError("lat and lon must be finite numeric values")

    lat_f = float(lat)
    lon_f = float(lon)

    if not (-90.0 <= lat_f <= 90.0):
        raise ValueError(f"lat out of range [-90, 90]: {lat_f}")
    if not (-180.0 <= lon_f <= 180.0):
        raise ValueError(f"lon out of range [-180, 180]: {lon_f}")

    return lat_f, lon_f


def validate_pollutant_value(value, name="pollutant"):
    """Validate a pollutant concentration measurement.

    Returns a numeric value (int or float) if valid and non-negative, or None
    if missing or invalid (bool, non-numeric, NaN, inf, or negative sentinel).
    """
    if value is None:
        return None
    if not is_finite_number(value):
        logger.warning("Ignoring invalid non-numeric value for %s: %r", name, value)
        return None
    if value < 0:
        logger.warning("Ignoring negative sensor value for %s: %r", name, value)
        return None
    return value


def validate_api_response_list(payload, key="results"):
    """Validate that an API JSON response is a dict containing a list at `key`."""
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object from API, got {type(payload).__name__}")
    results = payload.get(key)
    if results is None:
        return []
    if not isinstance(results, list):
        raise ValueError(f"Expected '{key}' to be a list, got {type(results).__name__}")
    return results


def validate_observation_record(record):
    """Validate an observation record matches the AirQualityReadings schema."""
    required = ("station_id", "timestamp", "location", "station_name", "lat", "lon", "aqi", "pm25", "pm10")
    if not isinstance(record, dict):
        raise ValueError("Observation record must be a dict")
    for field in required:
        if field not in record:
            raise ValueError(f"Observation record missing required field '{field}'")

    if not isinstance(record["station_id"], str) or not record["station_id"].strip():
        raise ValueError("Observation 'station_id' must be a non-empty string")
    if not isinstance(record["location"], str) or not record["location"].strip():
        raise ValueError("Observation 'location' must be a non-empty string")
    if record["station_id"] == record["location"]:
        raise ValueError("Observation 'station_id' and 'location' must remain separate identifiers")
    if not isinstance(record["station_name"], str) or not record["station_name"].strip():
        raise ValueError("Observation 'station_name' must be a non-empty string")

    ts = normalize_utc(record["timestamp"])
    if ts is None or ts != record["timestamp"]:
        raise ValueError(f"Observation 'timestamp' must be UTC ISO 8601 ending in Z: {record['timestamp']!r}")

    validate_coordinates(record["lat"], record["lon"], allow_none=True)

    for field in ("aqi", "pm25", "pm10"):
        val = record[field]
        if val is not None and (not is_finite_number(val) or val < 0):
            raise ValueError(f"Observation '{field}' must be a non-negative finite number or null")

    return True


def validate_forecast_record(record):
    """Validate a forecast record matches the AirQualityForecasts schema."""
    required = ("location_id", "forecast_time", "updated_at", "predicted_aqi", "pm25", "pm10")
    if not isinstance(record, dict):
        raise ValueError("Forecast record must be a dict")
    for field in required:
        if field not in record:
            raise ValueError(f"Forecast record missing required field '{field}'")

    if not isinstance(record["location_id"], str) or not record["location_id"].strip():
        raise ValueError("Forecast 'location_id' must be a non-empty string")

    for ts_field in ("forecast_time", "updated_at"):
        ts = normalize_utc(record[ts_field])
        if ts is None or ts != record[ts_field]:
            raise ValueError(f"Forecast '{ts_field}' must be UTC ISO 8601 ending in Z: {record[ts_field]!r}")

    for field in ("predicted_aqi", "pm25", "pm10"):
        val = record[field]
        if val is not None and (not is_finite_number(val) or val < 0):
            raise ValueError(f"Forecast '{field}' must be a non-negative finite number or null")

    return True
