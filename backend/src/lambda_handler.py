"""AWS Lambda and API Gateway handler for CLEAR AIR WINDOW (Member 3).

Exposes:
- GET /stations
- GET /recommendations
"""

from datetime import datetime
import logging
import math
from typing import Any, Dict, Optional, Tuple

from .analyzer import compare_stations
from .config import Settings, load_settings
from .distance import InvalidLocationError, validate_coordinates
from .recommender import ForecastUnavailableError, recommend_clear_air_window
from .repository import (
    AirQualityRepository,
    DynamoDBRepository,
    MockFixturesRepository,
    RepositoryError,
)
from .responses import (
    api_response,
    error_response,
    recommendations_response,
    stations_response,
)

logger = logging.getLogger(__name__)
if not logger.handlers:
    logging.basicConfig(level=logging.INFO)


KNOWN_ROUTES = {"/stations", "/recommendations"}
# Reuse DynamoDBRepository (and its underlying boto3.resource) across warm Lambda invocations.
_DYNAMODB_REPO_CACHE: Dict[Tuple[str, str, str], DynamoDBRepository] = {}


def build_repository(settings: Settings) -> AirQualityRepository:
    """Create or reuse the configured repository (DynamoDB in AWS, mock locally)."""
    if settings.data_backend == "dynamodb":
        cache_key = (
            settings.aws_region,
            settings.readings_table,
            settings.forecasts_table,
        )
        cached = _DYNAMODB_REPO_CACHE.get(cache_key)
        if cached is None:
            cached = DynamoDBRepository(
                region_name=settings.aws_region,
                readings_table_name=settings.readings_table,
                forecasts_table_name=settings.forecasts_table,
            )
            _DYNAMODB_REPO_CACHE[cache_key] = cached
        return cached
    return MockFixturesRepository()


def _extract_http_method(event: Dict[str, Any]) -> str:
    if "httpMethod" in event and event["httpMethod"]:
        return str(event["httpMethod"]).upper()
    request_ctx = event.get("requestContext") or {}
    http_info = request_ctx.get("http") or {}
    if http_info.get("method"):
        return str(http_info["method"]).upper()
    return "GET"


def _extract_path(event: Dict[str, Any]) -> str:
    raw_path = event.get("path") or event.get("rawPath") or "/"
    path = str(raw_path).split("?", 1)[0].rstrip("/") or "/"

    if path in KNOWN_ROUTES:
        return path

    request_ctx = event.get("requestContext") or {}
    stage = str(request_ctx.get("stage") or "").strip("/")
    if stage and path.startswith(f"/{stage}/"):
        stripped = path[len(stage) + 1 :]
        if stripped in KNOWN_ROUTES:
            return stripped

    # API Gateway HTTP API / REST stage prefix fallback when stage is not populated
    # in requestContext (e.g. /prod/recommendations -> /recommendations).
    resource = str(event.get("resource") or "").rstrip("/")
    if resource in KNOWN_ROUTES:
        parts = [p for p in path.split("/") if p]
        if len(parts) == 2 and f"/{parts[1]}" == resource:
            return resource

    parts = [p for p in path.split("/") if p]
    if len(parts) == 2 and parts[0] in ("prod", "dev", "staging", "v1") and f"/{parts[1]}" in KNOWN_ROUTES:
        return f"/{parts[1]}"

    return path


def _extract_query_params(event: Dict[str, Any]) -> Dict[str, str]:
    merged: Dict[str, str] = {}

    multi_params = event.get("multiValueQueryStringParameters") or {}
    for k, values in multi_params.items():
        if isinstance(values, list) and values:
            non_null = [v for v in values if v is not None]
            if non_null:
                merged[str(k)] = str(non_null[-1])

    single_params = event.get("queryStringParameters") or {}
    for k, v in single_params.items():
        if v is not None:
            merged[str(k)] = str(v)

    return merged


def _handle_get_stations(
    params: Dict[str, str],
    repo: AirQualityRepository,
    settings: Settings,
    reference_time: Optional[datetime],
) -> Dict[str, Any]:
    raw_lat = params.get("lat")
    raw_lon = params.get("lon")
    location_param = (params.get("location") or "").strip()

    has_lat = raw_lat is not None and raw_lat.strip() != ""
    has_lon = raw_lon is not None and raw_lon.strip() != ""

    if has_lat != has_lon:
        return error_response(
            400,
            "INVALID_LOCATION",
            "Both 'lat' and 'lon' query parameters must be provided together.",
            allow_origin=settings.cors_allow_origin,
        )

    user_lat: Optional[float] = None
    user_lon: Optional[float] = None

    if has_lat and has_lon:
        try:
            user_lat, user_lon = validate_coordinates(raw_lat, raw_lon)
        except InvalidLocationError as exc:
            return error_response(
                400,
                "INVALID_LOCATION",
                str(exc),
                allow_origin=settings.cors_allow_origin,
            )
    elif not location_param:
        return error_response(
            400,
            "INVALID_LOCATION",
            "Provide valid 'lat' and 'lon' coordinates or a 'location' parameter.",
            allow_origin=settings.cors_allow_origin,
        )

    max_radius_km: Optional[float] = None
    if "max_radius_km" in params and params["max_radius_km"].strip() != "":
        try:
            max_radius_km = float(params["max_radius_km"])
            if math.isnan(max_radius_km) or math.isinf(max_radius_km) or max_radius_km <= 0:
                raise ValueError("Radius must be positive.")
        except ValueError:
            return error_response(
                400,
                "INVALID_LOCATION",
                "Invalid 'max_radius_km': must be a positive number.",
                allow_origin=settings.cors_allow_origin,
            )

    # Filter by location whenever explicitly provided (even alongside lat/lon),
    # so unrelated cities are not returned under a specific city query.
    filter_location = location_param or None
    raw_stations = repo.get_stations_with_latest_readings(location=filter_location)

    if not raw_stations:
        return error_response(
            404,
            "DATA_NOT_AVAILABLE",
            "Air-quality information is currently unavailable.",
            allow_origin=settings.cors_allow_origin,
        )

    compared = compare_stations(
        station_readings=raw_stations,
        user_lat=user_lat,
        user_lon=user_lon,
        reference_time=reference_time,
        fresh_max_minutes=settings.fresh_max_minutes,
        delayed_max_minutes=settings.delayed_max_minutes,
        max_radius_km=max_radius_km,
    )

    if not compared:
        return error_response(
            404,
            "DATA_NOT_AVAILABLE",
            "No monitoring stations found within the requested area.",
            allow_origin=settings.cors_allow_origin,
        )

    if location_param:
        response_location = location_param
    else:
        nearest_loc = next(
            (
                str(s.get("location")).strip()
                for s in raw_stations
                if s.get("location")
            ),
            None,
        )
        response_location = nearest_loc or f"{user_lat:.4f}, {user_lon:.4f}"

    return stations_response(
        location=response_location,
        stations=compared,
        allow_origin=settings.cors_allow_origin,
    )


def _handle_get_recommendations(
    params: Dict[str, str],
    repo: AirQualityRepository,
    settings: Settings,
    reference_time: Optional[datetime],
) -> Dict[str, Any]:
    location = (params.get("location") or "").strip()
    if not location:
        return error_response(
            400,
            "INVALID_LOCATION",
            "Query parameter 'location' is required.",
            allow_origin=settings.cors_allow_origin,
        )

    window_hours = 1
    if "window_hours" in params and params["window_hours"].strip() != "":
        try:
            window_hours = int(params["window_hours"])
            if window_hours < 1 or window_hours > 3:
                raise ValueError("window_hours out of range")
        except ValueError:
            return error_response(
                400,
                "INVALID_LOCATION",
                "Invalid 'window_hours': must be an integer between 1 and 3.",
                allow_origin=settings.cors_allow_origin,
            )

    raw_forecasts = repo.get_forecasts_for_location(location)
    if not raw_forecasts:
        return error_response(
            404,
            "FORECAST_UNAVAILABLE",
            f"Forecast information is currently unavailable for '{location}'.",
            allow_origin=settings.cors_allow_origin,
        )

    try:
        result = recommend_clear_air_window(
            raw_forecasts=raw_forecasts,
            reference_time=reference_time,
            min_horizon_hours=settings.recommendation_min_hours,
            horizon_hours=settings.recommendation_max_hours,
            window_hours=window_hours,
            forecast_stale_hours=settings.forecast_stale_hours,
        )
    except ForecastUnavailableError as exc:
        return error_response(
            404,
            "FORECAST_UNAVAILABLE",
            str(exc),
            allow_origin=settings.cors_allow_origin,
        )

    return recommendations_response(
        location=location,
        start=result.start,
        end=result.end,
        forecast_aqi=result.forecast_aqi,
        assessment=result.assessment,
        reason=result.reason,
        forecast_updated_at=result.forecast_updated_at,
        allow_origin=settings.cors_allow_origin,
    )


def handle_request(
    event: Dict[str, Any],
    repository: Optional[AirQualityRepository] = None,
    settings: Optional[Settings] = None,
    reference_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Core request router testable with injected repository and reference time."""
    cfg = settings or load_settings()

    try:
        method = _extract_http_method(event)
        path = _extract_path(event)

        if method == "OPTIONS":
            return api_response(200, {"success": True}, allow_origin=cfg.cors_allow_origin)

        if method != "GET":
            return error_response(
                405,
                "METHOD_NOT_ALLOWED",
                f"HTTP method '{method}' is not supported. Use GET or OPTIONS.",
                allow_origin=cfg.cors_allow_origin,
                extra_headers={"Allow": "GET,OPTIONS"},
            )

        repo = repository or build_repository(cfg)
        params = _extract_query_params(event)

        if path == "/stations":
            return _handle_get_stations(params, repo, cfg, reference_time)
        if path == "/recommendations":
            return _handle_get_recommendations(params, repo, cfg, reference_time)

        return error_response(
            404,
            "NOT_FOUND",
            f"Endpoint '{path}' was not found.",
            allow_origin=cfg.cors_allow_origin,
        )
    except RepositoryError as exc:
        logger.error("Repository failure: %s", exc)
        return error_response(
            500,
            "INTERNAL_ERROR",
            "Failed to retrieve air-quality data from storage.",
            allow_origin=cfg.cors_allow_origin,
        )
    except Exception:
        logger.exception("Unhandled error in lambda_handler")
        return error_response(
            500,
            "INTERNAL_ERROR",
            "An internal backend processing error occurred.",
            allow_origin=cfg.cors_allow_origin,
        )


def lambda_handler(event: Dict[str, Any], context: Any = None) -> Dict[str, Any]:
    """AWS Lambda entry point for API Gateway integration."""
    return handle_request(event or {})
