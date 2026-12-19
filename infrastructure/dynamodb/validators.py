"""Schema validation, UTC ISO 8601 normalization, and DynamoDB serialization helpers.

Designed for Member 2 (write path) and Member 4 (validation & testing) of
CLEAR AIR WINDOW. Uses Python standard library only so it has zero runtime
dependencies and works in AWS Lambda and local testing.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import math
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

READINGS_TABLE_NAME = "AirQualityReadings"
FORECASTS_TABLE_NAME = "AirQualityForecasts"

READINGS_REQUIRED_KEYS = ("station_id", "timestamp", "location")
READINGS_NULLABLE_NUMERIC_KEYS = ("lat", "lon", "aqi", "pm25", "pm10")
READINGS_ALL_EXPECTED_KEYS = (
    "station_id",
    "timestamp",
    "station_name",
    "location",
    "lat",
    "lon",
    "aqi",
    "pm25",
    "pm10",
)

FORECASTS_REQUIRED_KEYS = ("location_id", "forecast_time", "updated_at")
FORECASTS_NULLABLE_NUMERIC_KEYS = ("predicted_aqi", "pm25", "pm10")
FORECASTS_ALL_EXPECTED_KEYS = (
    "location_id",
    "forecast_time",
    "predicted_aqi",
    "pm25",
    "pm10",
    "updated_at",
)

MAX_CLOCK_SKEW_MINUTES = 5
_STRICT_UTC_ISO_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$"
)
FORBIDDEN_LOG_KEYS = frozenset(
    {
        "aws_access_key_id",
        "aws_secret_access_key",
        "aws_session_token",
        "api_key",
        "apikey",
        "authorization",
        "x-api-key",
        "password",
        "secret",
        "token",
        "cookie",
    }
)


class SchemaValidationError(ValueError):
    """Raised when an item violates the AirQualityReadings or AirQualityForecasts schema."""


def parse_strict_utc_iso8601(
    value: Any,
    field_name: str,
    *,
    reference_time: Optional[datetime] = None,
    reject_future: bool = False,
    max_future_skew_minutes: int = MAX_CLOCK_SKEW_MINUTES,
) -> Tuple[datetime, str]:
    """Parse and validate a strict UTC ISO 8601 timestamp string.

    Requires an explicit UTC indicator ('Z' or '+00:00'). Naive timestamps and
    non-UTC offsets are rejected to preserve lexicographic sort-key ordering in
    DynamoDB.
    """
    if not isinstance(value, str) or not value.strip():
        raise SchemaValidationError(f"{field_name}: must be a non-empty UTC ISO 8601 string.")

    cleaned = value.strip()
    if not _STRICT_UTC_ISO_RE.match(cleaned):
        raise SchemaValidationError(
            f"{field_name}: invalid UTC ISO 8601 format '{cleaned}' "
            "(expected YYYY-MM-DDTHH:MM:SSZ or +00:00)."
        )

    iso_candidate = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
    try:
        parsed = datetime.fromisoformat(iso_candidate)
    except ValueError as exc:
        raise SchemaValidationError(f"{field_name}: invalid calendar date/time '{cleaned}'.") from exc

    parsed_utc = parsed.astimezone(timezone.utc)
    if reject_future:
        now_utc = (reference_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
        skew_minutes = (parsed_utc - now_utc).total_seconds() / 60.0
        if skew_minutes > max_future_skew_minutes:
            raise SchemaValidationError(
                f"{field_name}: timestamp '{cleaned}' is in the future beyond "
                f"{max_future_skew_minutes}m clock-skew tolerance."
            )

    normalized = parsed_utc.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return parsed_utc, normalized


def _validate_non_empty_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise SchemaValidationError(
            f"{field_name}: expected String, got {type(value).__name__}."
        )
    cleaned = value.strip()
    if not cleaned:
        raise SchemaValidationError(f"{field_name}: must not be empty or whitespace.")
    return cleaned


def _validate_nullable_number(
    value: Any,
    field_name: str,
    *,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
) -> Optional[Decimal]:
    """Validate a nullable numeric measurement without ever converting None to 0."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise SchemaValidationError(f"{field_name}: expected Number or null, got bool.")
    if isinstance(value, str):
        raise SchemaValidationError(
            f"{field_name}: expected Number or null, got str '{value}'. "
            "Do not store numeric measurements as DynamoDB Strings."
        )
    if isinstance(value, Decimal):
        if value.is_nan() or value.is_infinite():
            raise SchemaValidationError(f"{field_name}: numeric value must be finite.")
        dec = value
    elif isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            raise SchemaValidationError(f"{field_name}: numeric value must be finite.")
        try:
            dec = Decimal(str(value))
        except InvalidOperation as exc:
            raise SchemaValidationError(f"{field_name}: invalid numeric value '{value}'.") from exc
    else:
        raise SchemaValidationError(
            f"{field_name}: expected Number or null, got {type(value).__name__}."
        )

    if min_value is not None and dec < Decimal(str(min_value)):
        raise SchemaValidationError(f"{field_name}: {dec} is below minimum {min_value}.")
    if max_value is not None and dec > Decimal(str(max_value)):
        raise SchemaValidationError(f"{field_name}: {dec} exceeds maximum {max_value}.")
    return dec


def validate_location_id(
    location_id: Any,
    *,
    allowed_locations: Optional[Sequence[str]] = None,
    field_name: str = "location_id",
) -> str:
    """Validate location_id / location string and optionally check exact match.

    DynamoDB partition key queries are case-sensitive; if allowed_locations is
    supplied, this enforces exact matching to prevent silent Query misses.
    """
    cleaned = _validate_non_empty_string(location_id, field_name)
    if allowed_locations is not None:
        if cleaned not in allowed_locations:
            lower_map = {loc.lower(): loc for loc in allowed_locations}
            hint = ""
            if cleaned.lower() in lower_map:
                hint = f" Did you mean exact case '{lower_map[cleaned.lower()]}'?"
            raise SchemaValidationError(
                f"{field_name}: unrecognized value '{cleaned}'.{hint}"
            )
    return cleaned


def validate_station_reading(
    record: Dict[str, Any],
    *,
    reference_time: Optional[datetime] = None,
    allowed_locations: Optional[Sequence[str]] = None,
    require_explicit_nulls: bool = True,
) -> Dict[str, Any]:
    """Validate and normalize one AirQualityReadings item.

    Preserves missing numeric fields as explicit None (DynamoDB NULL) when
    require_explicit_nulls=True so downstream consumers never mistake missing
    measurements for 0.
    """
    if not isinstance(record, dict):
        raise SchemaValidationError("Station reading record must be a dict.")

    station_id = _validate_non_empty_string(record.get("station_id"), "station_id")
    _, timestamp = parse_strict_utc_iso8601(
        record.get("timestamp"),
        "timestamp",
        reference_time=reference_time,
        reject_future=True,
    )
    location = validate_location_id(
        record.get("location"),
        allowed_locations=allowed_locations,
        field_name="location",
    )

    raw_station_name = record.get("station_name")
    if raw_station_name is None:
        station_name: Optional[str] = None
    else:
        station_name = _validate_non_empty_string(raw_station_name, "station_name")

    lat = _validate_nullable_number(record.get("lat"), "lat", min_value=-90.0, max_value=90.0)
    lon = _validate_nullable_number(record.get("lon"), "lon", min_value=-180.0, max_value=180.0)
    aqi = _validate_nullable_number(record.get("aqi"), "aqi", min_value=0.0)
    pm25 = _validate_nullable_number(record.get("pm25"), "pm25", min_value=0.0)
    pm10 = _validate_nullable_number(record.get("pm10"), "pm10", min_value=0.0)

    normalized: Dict[str, Any] = {
        "station_id": station_id,
        "timestamp": timestamp,
        "location": location,
    }
    optional_values = {
        "station_name": station_name,
        "lat": lat,
        "lon": lon,
        "aqi": aqi,
        "pm25": pm25,
        "pm10": pm10,
    }
    for key, val in optional_values.items():
        if val is not None or require_explicit_nulls or key in record:
            normalized[key] = val

    return normalized


def validate_forecast_record(
    record: Dict[str, Any],
    *,
    reference_time: Optional[datetime] = None,
    allowed_locations: Optional[Sequence[str]] = None,
    require_explicit_nulls: bool = True,
) -> Dict[str, Any]:
    """Validate and normalize one AirQualityForecasts item."""
    if not isinstance(record, dict):
        raise SchemaValidationError("Forecast record must be a dict.")

    location_id = validate_location_id(
        record.get("location_id"),
        allowed_locations=allowed_locations,
        field_name="location_id",
    )
    _, forecast_time = parse_strict_utc_iso8601(
        record.get("forecast_time"),
        "forecast_time",
        reference_time=reference_time,
        reject_future=False,
    )
    _, updated_at = parse_strict_utc_iso8601(
        record.get("updated_at"),
        "updated_at",
        reference_time=reference_time,
        reject_future=True,
    )

    predicted_aqi = _validate_nullable_number(
        record.get("predicted_aqi"), "predicted_aqi", min_value=0.0
    )
    pm25 = _validate_nullable_number(record.get("pm25"), "pm25", min_value=0.0)
    pm10 = _validate_nullable_number(record.get("pm10"), "pm10", min_value=0.0)

    normalized: Dict[str, Any] = {
        "location_id": location_id,
        "forecast_time": forecast_time,
        "updated_at": updated_at,
    }
    for key, val in (
        ("predicted_aqi", predicted_aqi),
        ("pm25", pm25),
        ("pm10", pm10),
    ):
        if val is not None or require_explicit_nulls or key in record:
            normalized[key] = val

    return normalized


def to_dynamodb_attribute_map(item: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Serialize a validated Python dict into a DynamoDB low-level AttributeValue map.

    Explicitly encodes Python None as {"NULL": True} so missing measurements
    are preserved cleanly in DynamoDB.
    """
    encoded: Dict[str, Dict[str, Any]] = {}
    for key, value in item.items():
        if value is None:
            encoded[key] = {"NULL": True}
        elif isinstance(value, bool):
            encoded[key] = {"BOOL": value}
        elif isinstance(value, (Decimal, int, float)):
            if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
                raise SchemaValidationError(f"{key}: cannot serialize non-finite float.")
            encoded[key] = {"N": str(value)}
        elif isinstance(value, str):
            encoded[key] = {"S": value}
        else:
            raise SchemaValidationError(
                f"{key}: unsupported DynamoDB attribute type '{type(value).__name__}'."
            )
    return encoded


def from_dynamodb_attribute_map(attr_map: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Deserialize a DynamoDB low-level AttributeValue map into a Python dict."""
    decoded: Dict[str, Any] = {}
    for key, typed_val in attr_map.items():
        if "NULL" in typed_val and typed_val["NULL"] is True:
            decoded[key] = None
        elif "S" in typed_val:
            decoded[key] = typed_val["S"]
        elif "N" in typed_val:
            decoded[key] = Decimal(typed_val["N"])
        elif "BOOL" in typed_val:
            decoded[key] = bool(typed_val["BOOL"])
        else:
            raise SchemaValidationError(
                f"{key}: unsupported AttributeValue encoding {list(typed_val.keys())}."
            )
    return decoded


def detect_duplicate_keys(
    records: Iterable[Dict[str, Any]], pk_field: str, sk_field: str
) -> List[Tuple[str, str]]:
    """Return duplicate (PK, SK) composite keys in a batch before BatchWriteItem."""
    seen = set()
    duplicates: List[Tuple[str, str]] = []
    for rec in records:
        key = (str(rec.get(pk_field) or "").strip(), str(rec.get(sk_field) or "").strip())
        if key in seen:
            duplicates.append(key)
        else:
            seen.add(key)
    return duplicates


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return redact_log_record(value)
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item) for item in value)
    return value


def redact_log_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively scrub secret or credential fields before emitting logs to CloudWatch."""
    sanitized: Dict[str, Any] = {}
    for key, value in record.items():
        if str(key).lower() in FORBIDDEN_LOG_KEYS:
            sanitized[key] = "[REDACTED]"
        else:
            sanitized[key] = _redact_value(value)
    return sanitized
