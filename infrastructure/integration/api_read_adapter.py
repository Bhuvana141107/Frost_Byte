"""Thin read-side storage adapter matching Member 3's repository contract.

Exposes the exact method signatures expected by Member 3's backend
(`origin/recommendation-engine/backend/src/repository.py`):
- get_stations_with_latest_readings(location: Optional[str] = None)
- get_forecasts_for_location(location_id: str)

Uses ONLY `dynamodb:Scan` and `dynamodb:Query` (matching ApiLambdaRole strictly),
preserves None (never substituting 0), logs structured redacted JSON, and emits
"Repository failure: ..." on storage errors so CloudWatch
ApiRepositoryErrorMetricFilter triggers reliably.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import math
import os
from typing import Any, Dict, List, Optional

from infrastructure.cloudwatch.logger import StructuredJsonLogger
from infrastructure.dynamodb.client import DatabaseError, _translate_error
from infrastructure.dynamodb.validators import (
    FORECASTS_TABLE_NAME,
    READINGS_TABLE_NAME,
)


def _parse_utc(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value.strip():
        return None
    cleaned = value.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _format_utc(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize_number(value: Any) -> Optional[float | int]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        if value.is_nan() or value.is_infinite():
            return None
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return int(value) if value.is_integer() else value
    return None


class ApiReadAdapter:
    """Least-privilege DynamoDB read adapter compatible with Member 3 APIs."""

    def __init__(
        self,
        region_name: str = "ap-southeast-2",
        *,
        readings_table_name: str = READINGS_TABLE_NAME,
        forecasts_table_name: str = FORECASTS_TABLE_NAME,
        dynamodb_resource: Any = None,
        logger: Optional[StructuredJsonLogger] = None,
    ) -> None:
        self.region_name = region_name
        self.readings_table_name = readings_table_name
        self.forecasts_table_name = forecasts_table_name
        self._resource = dynamodb_resource
        self.logger = logger

    def _get_resource(self) -> Any:
        if self._resource is None:
            try:
                import boto3  # type: ignore
            except ImportError as exc:
                raise DatabaseError(
                    "boto3 is required when no dynamodb_resource is injected."
                ) from exc
            self._resource = boto3.resource("dynamodb", region_name=self.region_name)
        return self._resource

    def _log_info(self, event: str, **metadata: Any) -> None:
        if self.logger is not None:
            self.logger.log_event("INFO", event, status="ok", **metadata)

    def _log_repo_failure(
        self, table_name: str, operation: str, err: DatabaseError, request_id: Optional[str]
    ) -> None:
        if self.logger is not None:
            # Message prefix matches ApiRepositoryErrorMetricFilter in CloudFormation.
            self.logger.log_event(
                "ERROR",
                f"Repository failure: {operation} on {table_name}",
                status="error",
                request_id=request_id,
                table_name=table_name,
                error_type=type(err).__name__,
                error_message=str(err),
            )

    def _scan_all(self, table: Any) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        kwargs: Dict[str, Any] = {}
        while True:
            resp = table.scan(**kwargs)
            items.extend(resp.get("Items", []))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
            kwargs["ExclusiveStartKey"] = last_key
        return items

    def _build_location_key_condition(self, location_id: str) -> Any:
        try:
            from boto3.dynamodb.conditions import Key  # type: ignore

            return Key("location_id").eq(location_id)
        except ImportError:
            if self._resource is not None:
                return {"Key": "location_id", "Eq": location_id}
            raise DatabaseError("boto3 is required when no dynamodb_resource is injected.")

    def get_stations_with_latest_readings(
        self,
        location: Optional[str] = None,
        *,
        request_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Read latest observation per station_id from AirQualityReadings."""
        try:
            table = self._get_resource().Table(self.readings_table_name)
            items = self._scan_all(table)
        except Exception as exc:
            translated = _translate_error(exc, self.readings_table_name, "Scan")
            self._log_repo_failure(self.readings_table_name, "Scan", translated, request_id)
            raise translated from exc

        if location:
            target = location.strip().lower()
            items = [
                it for it in items if str(it.get("location") or "").strip().lower() == target
            ]

        latest_by_station: Dict[str, Dict[str, Any]] = {}
        for item in items:
            sid = str(item.get("station_id") or "").strip()
            if not sid:
                continue
            item_dt = _parse_utc(item.get("timestamp"))
            existing = latest_by_station.get(sid)
            if existing is None:
                latest_by_station[sid] = item
                continue
            existing_dt = _parse_utc(existing.get("timestamp"))
            if item_dt is not None and (existing_dt is None or item_dt > existing_dt):
                latest_by_station[sid] = item

        normalized = [
            {
                "station_id": str(rec.get("station_id") or "").strip(),
                "station_name": str(rec["station_name"]).strip()
                if rec.get("station_name") is not None
                else None,
                "location": str(rec["location"]).strip()
                if rec.get("location") is not None
                else None,
                "lat": _normalize_number(rec.get("lat")),
                "lon": _normalize_number(rec.get("lon")),
                "aqi": _normalize_number(rec.get("aqi")),
                "pm25": _normalize_number(rec.get("pm25")),
                "pm10": _normalize_number(rec.get("pm10")),
                "timestamp": _format_utc(_parse_utc(rec.get("timestamp"))),
            }
            for rec in latest_by_station.values()
        ]
        self._log_info(
            "api_readings_read",
            request_id=request_id,
            table_name=self.readings_table_name,
            query_mode="scan",
            record_count=len(normalized),
        )
        return normalized

    def get_forecasts_for_location(
        self,
        location_id: str,
        *,
        request_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Query AirQualityForecasts by location_id with case-insensitive Scan fallback."""
        clean_location = location_id.strip()
        if not clean_location:
            return []

        query_mode = "query"
        try:
            table = self._get_resource().Table(self.forecasts_table_name)
            key_expr = self._build_location_key_condition(clean_location)
            items: List[Dict[str, Any]] = []
            kwargs: Dict[str, Any] = {"KeyConditionExpression": key_expr}
            while True:
                resp = table.query(**kwargs)
                items.extend(resp.get("Items", []))
                last_key = resp.get("LastEvaluatedKey")
                if not last_key:
                    break
                kwargs["ExclusiveStartKey"] = last_key

            if not items:
                query_mode = "scan_fallback"
                target = clean_location.lower()
                items = [
                    it
                    for it in self._scan_all(table)
                    if str(it.get("location_id") or "").strip().lower() == target
                ]
        except Exception as exc:
            translated = _translate_error(exc, self.forecasts_table_name, "Query")
            self._log_repo_failure(self.forecasts_table_name, "Query", translated, request_id)
            raise translated from exc

        normalized = [
            {
                "location_id": str(rec["location_id"]).strip()
                if rec.get("location_id") is not None
                else "",
                "forecast_time": _format_utc(_parse_utc(rec.get("forecast_time"))),
                "predicted_aqi": _normalize_number(rec.get("predicted_aqi")),
                "pm25": _normalize_number(rec.get("pm25")),
                "pm10": _normalize_number(rec.get("pm10")),
                "updated_at": _format_utc(_parse_utc(rec.get("updated_at"))),
            }
            for rec in items
        ]
        self._log_info(
            "api_forecasts_read",
            request_id=request_id,
            table_name=self.forecasts_table_name,
            query_mode=query_mode,
            record_count=len(normalized),
        )
        return normalized


def build_api_read_adapter_from_env(
    *,
    dynamodb_resource: Any = None,
    logger: Optional[StructuredJsonLogger] = None,
) -> ApiReadAdapter:
    """Create an ApiReadAdapter configured from Lambda environment variables."""
    region = os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-southeast-2"))
    readings_table = os.getenv("DYNAMODB_READINGS_TABLE", READINGS_TABLE_NAME)
    forecasts_table = os.getenv("DYNAMODB_FORECASTS_TABLE", FORECASTS_TABLE_NAME)
    resolved_logger = logger or StructuredJsonLogger(service="clear-air-window-api")
    return ApiReadAdapter(
        region_name=region,
        readings_table_name=readings_table,
        forecasts_table_name=forecasts_table,
        dynamodb_resource=dynamodb_resource,
        logger=resolved_logger,
    )


__all__ = ["ApiReadAdapter", "build_api_read_adapter_from_env"]
