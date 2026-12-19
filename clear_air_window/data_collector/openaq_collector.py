import logging
import os

import requests

from .config import DEFAULT_REQUEST_TIMEOUT_SECONDS, validate_location_entry
from .time_utils import normalize_utc
from .validation import (
    validate_api_response_list,
    validate_coordinates,
    validate_observation_record,
    validate_pollutant_value,
)

logger = logging.getLogger(__name__)

BASE_URL = "https://api.openaq.org/v3"

_PRIMARY_POLLUTANTS = {
    "pm25": "pm25",
    "pm2.5": "pm25",
    "pm2_5": "pm25",
    "pm10": "pm10",
}

_ADDITIONAL_POLLUTANTS = {
    "no2": "no2",
    "so2": "so2",
    "o3": "o3",
    "co": "co",
}


def _get(path, api_key, params=None, timeout=DEFAULT_REQUEST_TIMEOUT_SECONDS):
    url = f"{BASE_URL}{path}"
    try:
        response = requests.get(
            url,
            headers={"X-API-Key": api_key},
            params=params,
            timeout=timeout,
        )
        response.raise_for_status()
    except requests.exceptions.Timeout:
        logger.error("OpenAQ request timed out after %ss: %s", timeout, path)
        raise
    except requests.exceptions.HTTPError as exc:
        resp = getattr(exc, "response", None)
        status = getattr(resp, "status_code", None)
        if status in (401, 403):
            logger.error("OpenAQ authentication failed (HTTP %s) for %s. Check OPENAQ_API_KEY.", status, path)
        elif status == 404:
            logger.error("OpenAQ resource not found (HTTP 404) for %s.", path)
        elif status == 429:
            logger.error("OpenAQ rate limit reached (HTTP 429) for %s.", path)
        else:
            logger.error("OpenAQ HTTP error (status=%s) for %s: %s", status, path, exc)
        raise
    except requests.exceptions.RequestException as exc:
        logger.error("OpenAQ request error for %s: %s", path, exc)
        raise

    try:
        return response.json()
    except ValueError as exc:
        logger.error("OpenAQ returned invalid JSON for %s: %s", path, exc)
        raise ValueError(f"OpenAQ returned invalid JSON for {path}") from exc


def _build_sensor_parameter_map(meta):
    """Map OpenAQ v3 sensor IDs to lowercase parameter names from location metadata."""
    sensor_map = {}
    sensors = meta.get("sensors") if isinstance(meta, dict) else None
    if not isinstance(sensors, list):
        return sensor_map

    for sensor in sensors:
        if not isinstance(sensor, dict):
            continue
        sensor_id = sensor.get("id")
        param = sensor.get("parameter")
        param_name = param.get("name") if isinstance(param, dict) else None
        if sensor_id is not None and isinstance(param_name, str) and param_name.strip():
            sensor_map[sensor_id] = param_name.strip().lower()
    return sensor_map


def _resolve_coordinates(meta, entry):
    """Resolve and validate coordinates from API metadata with config fallback."""
    coords = meta.get("coordinates") if isinstance(meta, dict) else None
    if isinstance(coords, dict):
        raw_lat = coords.get("latitude")
        raw_lon = coords.get("longitude")
        if raw_lat is not None or raw_lon is not None:
            try:
                return validate_coordinates(raw_lat, raw_lon, allow_none=False)
            except ValueError as exc:
                logger.warning(
                    "Invalid coordinates from OpenAQ for %s (%s): %s. Falling back to config.",
                    entry["station_id"],
                    entry["location_name"],
                    exc,
                )
    return entry["lat"], entry["lon"]


def deduplicate_observations(records):
    """Deduplicate observation records by canonical (station_id, timestamp).

    When duplicates occur, keeps the record with the most non-null primary
    pollutant measurements (breaking ties by keeping the later record).
    """
    deduped = {}
    for record in records:
        key = (record["station_id"], record["timestamp"])
        existing = deduped.get(key)
        if existing is None:
            deduped[key] = record
            continue

        logger.warning(
            "Duplicate observation detected for station_id=%s timestamp=%s",
            key[0],
            key[1],
        )
        new_score = sum(1 for f in ("pm25", "pm10", "lat", "lon") if record.get(f) is not None)
        old_score = sum(1 for f in ("pm25", "pm10", "lat", "lon") if existing.get(f) is not None)
        if new_score >= old_score:
            deduped[key] = record
    return list(deduped.values())


def collect_station_observation(location, api_key=None, timeout=DEFAULT_REQUEST_TIMEOUT_SECONDS):
    """Fetch latest sensor values for one configured canonical station via OpenAQ v3.

    Uses canonical `station_id` and `location_id` strictly rather than external
    API IDs. OpenAQ supplies pollutant concentrations, not a CPCB India AQI
    value; `aqi` is always kept null unless a verified AQI source is integrated
    separately. Missing or invalid pollutant measurements remain null.
    """
    entry = validate_location_entry(location)
    openaq_location_id = entry["openaq_location_id"]

    if openaq_location_id is None:
        logger.warning(
            "Station %s (%s) has no verified openaq_location_id configured; skipping observation collection.",
            entry["station_id"],
            entry["location_name"],
        )
        return None

    resolved_api_key = (api_key if api_key is not None else os.getenv("OPENAQ_API_KEY") or "").strip()
    if not resolved_api_key or resolved_api_key == "replace_me":
        raise RuntimeError("OPENAQ_API_KEY is not configured")

    metadata_payload = _get(f"/locations/{openaq_location_id}", resolved_api_key, timeout=timeout)
    latest_payload = _get(f"/locations/{openaq_location_id}/latest", resolved_api_key, timeout=timeout)

    metadata = validate_api_response_list(metadata_payload, key="results")
    latest = validate_api_response_list(latest_payload, key="results")

    meta = metadata[0] if metadata and isinstance(metadata[0], dict) else {}
    sensor_map = _build_sensor_parameter_map(meta)
    lat, lon = _resolve_coordinates(meta, entry)

    if not latest:
        logger.warning(
            "OpenAQ returned empty latest readings for station %s (openaq_location_id=%s).",
            entry["station_id"],
            openaq_location_id,
        )
        return None

    # Track the newest valid timestamped reading per pollutant parameter.
    primary_latest = {}
    additional_latest = {}
    valid_timestamps = []

    for item in latest:
        if not isinstance(item, dict):
            logger.warning("Skipping non-object OpenAQ latest entry for %s", entry["station_id"])
            continue

        dt_obj = item.get("datetime")
        raw_dt = dt_obj.get("utc") if isinstance(dt_obj, dict) else None
        ts = normalize_utc(raw_dt)
        if ts is None:
            logger.warning(
                "Skipping OpenAQ reading with missing/invalid timestamp for %s: %r",
                entry["station_id"],
                raw_dt,
            )
            continue
        valid_timestamps.append(ts)

        param_obj = item.get("parameter")
        raw_param = param_obj.get("name") if isinstance(param_obj, dict) else None
        if isinstance(raw_param, str) and raw_param.strip():
            param_name = raw_param.strip().lower()
        else:
            param_name = sensor_map.get(item.get("sensorsId"), "")

        if not param_name:
            continue

        value = validate_pollutant_value(item.get("value"), name=param_name)
        if param_name in _PRIMARY_POLLUTANTS:
            canonical_param = _PRIMARY_POLLUTANTS[param_name]
            prev = primary_latest.get(canonical_param)
            if prev is None or ts >= prev[0]:
                primary_latest[canonical_param] = (ts, value)
        elif param_name in _ADDITIONAL_POLLUTANTS and value is not None:
            canonical_param = _ADDITIONAL_POLLUTANTS[param_name]
            prev = additional_latest.get(canonical_param)
            if prev is None or ts >= prev[0]:
                additional_latest[canonical_param] = (ts, value)

    timestamp = max(valid_timestamps, default=None)
    if timestamp is None:
        logger.warning(
            "No valid timestamped OpenAQ readings available for station %s (openaq_location_id=%s).",
            entry["station_id"],
            openaq_location_id,
        )
        return None

    record = {
        "station_id": entry["station_id"],
        "timestamp": timestamp,
        "location": entry["location_id"],
        "station_name": entry["station_name"],
        "lat": lat,
        "lon": lon,
        "aqi": None,
        "pm25": primary_latest["pm25"][1] if "pm25" in primary_latest else None,
        "pm10": primary_latest["pm10"][1] if "pm10" in primary_latest else None,
        "external_source": "openaq_v3",
        "external_station_id": str(openaq_location_id),
        "source": "OpenAQ v3",
        "source_url": f"{BASE_URL}/locations/{openaq_location_id}/latest",
    }

    external_name = meta.get("name")
    if isinstance(external_name, str) and external_name.strip():
        record["external_station_name"] = external_name.strip()

    if additional_latest:
        record["additional_pollutants"] = {
            k: v[1] for k, v in sorted(additional_latest.items())
        }

    validate_observation_record(record)
    logger.info(
        "Collected observation for station_id=%s location=%s timestamp=%s pm25=%s pm10=%s aqi=None",
        record["station_id"],
        record["location"],
        record["timestamp"],
        record["pm25"],
        record["pm10"],
    )
    return record
