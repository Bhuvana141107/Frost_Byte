import json
import logging

from .config import (
    is_forecast_configured,
    is_observation_configured,
    load_locations,
    load_settings,
)
from .dynamodb_writer import DynamoWriter
from .forecast_collector import collect_hourly_forecast
from .openaq_collector import collect_station_observation
from .time_utils import utc_now_iso

logger = logging.getLogger(__name__)


def _configure_logging(level_name):
    level = getattr(logging, str(level_name).upper(), logging.INFO)
    if not isinstance(level, int):
        level = logging.INFO
    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    logger.setLevel(level)


def _create_writer(region, readings_table, forecasts_table):
    return DynamoWriter(region, readings_table, forecasts_table)


def _resolve_forecast_hours(event, default_hours):
    if isinstance(event, dict) and "forecast_hours" in event:
        value = event["forecast_hours"]
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            logger.warning(
                "Invalid forecast_hours override %r in event; using default %d",
                value,
                default_hours,
            )
            return default_hours
        return value
    return default_hours


def lambda_handler(event, context):
    """AWS Lambda entry point suitable for EventBridge scheduled execution."""
    run_timestamp = utc_now_iso()

    try:
        settings = load_settings()
    except Exception as exc:
        logger.exception("Invalid collector configuration")
        return {
            "success": False,
            "run_timestamp": run_timestamp,
            "message": f"Invalid configuration: {exc}",
            "observations_written": 0,
            "observations_skipped_duplicates": 0,
            "forecasts_written": 0,
            "unconfigured_observations": [],
            "unconfigured_forecasts": [],
            "failures": [{"location": "config", "kind": "config", "error": str(exc)}],
        }

    _configure_logging(settings["log_level"])

    region = settings["aws_region"]
    readings_table = settings["readings_table"]
    forecasts_table = settings["forecasts_table"]
    forecast_hours = _resolve_forecast_hours(event, settings["forecast_hours"])
    timeout = settings["request_timeout_seconds"]

    logger.info(
        "Starting CLEAR AIR WINDOW data collection run at %s (region=%s, readings_table=%s, "
        "forecasts_table=%s, forecast_hours=%d)",
        run_timestamp,
        region,
        readings_table,
        forecasts_table,
        forecast_hours,
    )

    try:
        locations = load_locations(settings["locations_file"])
    except Exception as exc:
        logger.exception("Failed to load locations configuration")
        return {
            "success": False,
            "run_timestamp": run_timestamp,
            "region": region,
            "readings_table": readings_table,
            "forecasts_table": forecasts_table,
            "message": f"Failed to load locations: {exc}",
            "observations_written": 0,
            "observations_skipped_duplicates": 0,
            "forecasts_written": 0,
            "unconfigured_observations": [],
            "unconfigured_forecasts": [],
            "failures": [{"location": "config", "kind": "locations", "error": str(exc)}],
        }

    if not locations:
        logger.warning("No locations configured. Add canonical location mappings in config/locations.json.")
        return {
            "success": False,
            "run_timestamp": run_timestamp,
            "region": region,
            "readings_table": readings_table,
            "forecasts_table": forecasts_table,
            "message": "No locations configured",
            "observations_written": 0,
            "observations_skipped_duplicates": 0,
            "forecasts_written": 0,
            "unconfigured_observations": [],
            "unconfigured_forecasts": [],
            "failures": [],
        }

    writer = None

    def get_writer():
        nonlocal writer
        if writer is None:
            writer = _create_writer(region, readings_table, forecasts_table)
        return writer

    observations_written = 0
    observations_skipped_duplicates = 0
    forecasts_written = 0
    unconfigured_observations = []
    unconfigured_forecasts = []
    failures = []

    for location in locations:
        location_id = location.get("location_id", "unknown")
        station_id = location.get("station_id", "unknown")
        label = location.get("location_name", location_id)

        if not is_observation_configured(location):
            logger.warning(
                "Skipping unconfigured observation station_id=%s location_id=%s (%s): "
                "no verified openaq_location_id.",
                station_id,
                location_id,
                label,
            )
            unconfigured_observations.append(station_id)
        else:
            try:
                observation = collect_station_observation(location, timeout=timeout)
                if observation is not None:
                    written = get_writer().put_observation(observation)
                    if written:
                        observations_written += 1
                    else:
                        observations_skipped_duplicates += 1
                else:
                    logger.warning("No valid OpenAQ observation available for %s (%s)", label, station_id)
            except Exception as exc:
                logger.exception("Observation collection/write failed for %s (%s)", label, station_id)
                failures.append({
                    "location_id": location_id,
                    "station_id": station_id,
                    "location": label,
                    "kind": "observation",
                    "error": str(exc),
                })

        if not is_forecast_configured(location):
            logger.warning(
                "Skipping unconfigured forecast location_id=%s (%s): missing verified coordinates.",
                location_id,
                label,
            )
            unconfigured_forecasts.append(location_id)
        else:
            try:
                forecasts = collect_hourly_forecast(
                    location,
                    forecast_hours=forecast_hours,
                    timeout=timeout,
                )
                if forecasts:
                    forecasts_written += get_writer().put_forecasts(forecasts)
                else:
                    logger.warning("No valid forecast data returned for %s (%s)", label, location_id)
            except Exception as exc:
                logger.exception("Forecast collection/write failed for %s (%s)", label, location_id)
                failures.append({
                    "location_id": location_id,
                    "station_id": station_id,
                    "location": label,
                    "kind": "forecast",
                    "error": str(exc),
                })

    result = {
        "success": len(failures) == 0,
        "run_timestamp": run_timestamp,
        "region": region,
        "readings_table": readings_table,
        "forecasts_table": forecasts_table,
        "observations_written": observations_written,
        "observations_skipped_duplicates": observations_skipped_duplicates,
        "forecasts_written": forecasts_written,
        "unconfigured_observations": unconfigured_observations,
        "unconfigured_forecasts": unconfigured_forecasts,
        "failures": failures,
    }
    logger.info("Collection result: %s", json.dumps(result))
    return result
