import logging

import requests

from .config import DEFAULT_FORECAST_HOURS, DEFAULT_REQUEST_TIMEOUT_SECONDS, validate_location_entry
from .time_utils import normalize_utc, utc_now_iso
from .validation import validate_forecast_record, validate_pollutant_value

logger = logging.getLogger(__name__)

BASE_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
AQI_LIMITATION_NOTE = (
    "Open-Meteo US AQI is not CPCB India AQI; predicted_aqi is intentionally left null "
    "until a verified CPCB-compatible AQI source or validated conversion method is integrated."
)


def deduplicate_forecasts(records):
    """Deduplicate forecast records by (location_id, forecast_time).

    When duplicate timestamps occur, keeps the record with more non-null
    pollutant measurements (breaking ties by keeping the later record).
    """
    deduped = {}
    for record in records:
        key = (record["location_id"], record["forecast_time"])
        existing = deduped.get(key)
        if existing is None:
            deduped[key] = record
            continue

        logger.warning(
            "Duplicate forecast detected for location_id=%s forecast_time=%s",
            key[0],
            key[1],
        )
        new_score = sum(1 for f in ("pm25", "pm10") if record.get(f) is not None)
        old_score = sum(1 for f in ("pm25", "pm10") if existing.get(f) is not None)
        if new_score >= old_score:
            deduped[key] = record
    return list(deduped.values())


def collect_hourly_forecast(
    location,
    forecast_hours=DEFAULT_FORECAST_HOURS,
    timeout=DEFAULT_REQUEST_TIMEOUT_SECONDS,
):
    """Fetch hourly PM2.5 and PM10 forecast data from Open-Meteo Air Quality API.

    Open-Meteo's US AQI index is not CPCB India AQI and must not be presented
    as Indian AQI. `predicted_aqi` is intentionally kept null until a verified
    CPCB-compatible AQI source or validated conversion method is integrated.
    """
    entry = validate_location_entry(location)

    if isinstance(forecast_hours, bool) or not isinstance(forecast_hours, int) or forecast_hours <= 0:
        raise ValueError(f"forecast_hours must be a positive integer, got {forecast_hours!r}")

    if entry["lat"] is None or entry["lon"] is None:
        logger.warning(
            "Location %s (%s) has no verified coordinates configured; skipping forecast collection.",
            entry["location_id"],
            entry["location_name"],
        )
        return []

    params = {
        "latitude": entry["lat"],
        "longitude": entry["lon"],
        "hourly": "pm2_5,pm10",
        "forecast_hours": forecast_hours,
        "timezone": "UTC",
    }

    try:
        response = requests.get(BASE_URL, params=params, timeout=timeout)
        response.raise_for_status()
    except requests.exceptions.Timeout:
        logger.error(
            "Open-Meteo forecast request timed out after %ss for %s",
            timeout,
            entry["location_id"],
        )
        raise
    except requests.exceptions.HTTPError as exc:
        resp = getattr(exc, "response", None)
        status = getattr(resp, "status_code", None)
        logger.error(
            "Open-Meteo HTTP error (status=%s) for %s: %s",
            status,
            entry["location_id"],
            exc,
        )
        raise
    except requests.exceptions.RequestException as exc:
        logger.error("Open-Meteo request error for %s: %s", entry["location_id"], exc)
        raise

    try:
        payload = response.json()
    except ValueError as exc:
        logger.error("Open-Meteo returned invalid JSON for %s: %s", entry["location_id"], exc)
        raise ValueError(f"Open-Meteo returned invalid JSON for {entry['location_id']}") from exc

    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object from Open-Meteo, got {type(payload).__name__}")

    hourly = payload.get("hourly")
    if hourly is None:
        logger.warning("Open-Meteo response missing 'hourly' data for %s.", entry["location_id"])
        return []
    if not isinstance(hourly, dict):
        raise ValueError(f"Expected Open-Meteo 'hourly' to be a dict, got {type(hourly).__name__}")

    times = hourly.get("time")
    if times is None or (isinstance(times, list) and not times):
        logger.warning("Open-Meteo returned empty hourly forecast for %s.", entry["location_id"])
        return []
    if not isinstance(times, list):
        raise ValueError(f"Expected Open-Meteo 'hourly.time' to be a list, got {type(times).__name__}")

    pm25_values = hourly.get("pm2_5")
    pm10_values = hourly.get("pm10")
    if pm25_values is None:
        pm25_values = []
    elif not isinstance(pm25_values, list):
        raise ValueError("Expected Open-Meteo 'hourly.pm2_5' to be a list")
    if pm10_values is None:
        pm10_values = []
    elif not isinstance(pm10_values, list):
        raise ValueError("Expected Open-Meteo 'hourly.pm10' to be a list")

    updated_at = utc_now_iso()
    records = []

    for i, raw_time in enumerate(times):
        forecast_time = normalize_utc(raw_time)
        if forecast_time is None:
            logger.warning(
                "Skipping forecast entry with invalid timestamp for %s: %r",
                entry["location_id"],
                raw_time,
            )
            continue

        raw_pm25 = pm25_values[i] if i < len(pm25_values) else None
        raw_pm10 = pm10_values[i] if i < len(pm10_values) else None

        record = {
            "location_id": entry["location_id"],
            "forecast_time": forecast_time,
            "updated_at": updated_at,
            "predicted_aqi": None,
            "pm25": validate_pollutant_value(raw_pm25, name="pm25"),
            "pm10": validate_pollutant_value(raw_pm10, name="pm10"),
            "aqi_index_note": AQI_LIMITATION_NOTE,
            "source": "Open-Meteo Air Quality API",
            "source_url": BASE_URL,
        }
        validate_forecast_record(record)
        records.append(record)

    deduped = deduplicate_forecasts(records)
    logger.info(
        "Collected %d hourly forecast records for location_id=%s (predicted_aqi=None)",
        len(deduped),
        entry["location_id"],
    )
    return deduped
