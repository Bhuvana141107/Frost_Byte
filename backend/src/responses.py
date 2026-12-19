"""JSON response and error builders strictly following API_CONTRACT.md."""

import json
from typing import Any, Dict, List, Optional


VALID_ERROR_CODES = {
    "DATA_NOT_AVAILABLE",
    "INVALID_LOCATION",
    "API_FAILURE",
    "INTERNAL_ERROR",
    "FORECAST_UNAVAILABLE",
    "METHOD_NOT_ALLOWED",
    "NOT_FOUND",
}


def build_cors_headers(allow_origin: str = "*") -> Dict[str, str]:
    """Return standard JSON and CORS headers for API Gateway responses."""
    return {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": allow_origin,
        "Access-Control-Allow-Headers": "Content-Type,Authorization",
        "Access-Control-Allow-Methods": "GET,OPTIONS",
    }


def api_response(
    status_code: int,
    payload: Dict[str, Any],
    allow_origin: str = "*",
    extra_headers: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Wrap a JSON payload in an AWS API Gateway Lambda Proxy response."""
    headers = build_cors_headers(allow_origin)
    if extra_headers:
        headers.update(extra_headers)
    return {
        "statusCode": status_code,
        "headers": headers,
        "body": json.dumps(payload),
    }


def error_response(
    status_code: int,
    code: str,
    message: str,
    allow_origin: str = "*",
    extra_headers: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Build a standard API_CONTRACT.md error response."""
    safe_code = code if code in VALID_ERROR_CODES else "INTERNAL_ERROR"
    payload = {
        "success": False,
        "error": {
            "code": safe_code,
            "message": message,
        },
    }
    return api_response(
        status_code,
        payload,
        allow_origin=allow_origin,
        extra_headers=extra_headers,
    )


def stations_response(
    location: str,
    stations: List[Dict[str, Any]],
    allow_origin: str = "*",
) -> Dict[str, Any]:
    """Build GET /stations response matching API_CONTRACT.md."""
    payload = {
        "success": True,
        "location": location,
        "stations": stations,
    }
    return api_response(200, payload, allow_origin=allow_origin)


def recommendations_response(
    location: str,
    start: str,
    end: str,
    forecast_aqi: Optional[float],
    assessment: str,
    reason: str,
    forecast_updated_at: str,
    allow_origin: str = "*",
) -> Dict[str, Any]:
    """Build GET /recommendations response matching API_CONTRACT.md."""
    payload = {
        "success": True,
        "location": location,
        "recommended_window": {
            "start": start,
            "end": end,
        },
        "forecast_aqi": forecast_aqi,
        "assessment": assessment,
        "reason": reason,
        "forecast_updated_at": forecast_updated_at,
    }
    return api_response(200, payload, allow_origin=allow_origin)
