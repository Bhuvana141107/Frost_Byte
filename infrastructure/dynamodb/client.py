"""Runtime DynamoDB write adapter for CLEAR AIR WINDOW (Member 4).

Provides a reusable, least-privilege write layer matching CollectorLambdaRole
(`dynamodb:PutItem` and `dynamodb:BatchWriteItem` ONLY — never Scan/Query/Delete).

Works with:
1. Low-level boto3 DynamoDB client (`boto3.client("dynamodb")`) using explicit
   AttributeValue maps (`{"NULL": True}`, `{"N": "..."}`, `{"S": "..."}`).
2. Local fake/mock clients in offline unit tests (zero AWS dependency at import).
"""

from __future__ import annotations

from datetime import datetime
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from infrastructure.cloudwatch.logger import StructuredJsonLogger
from infrastructure.dynamodb.validators import (
    FORECASTS_TABLE_NAME,
    READINGS_TABLE_NAME,
    SchemaValidationError,
    detect_duplicate_keys,
    to_dynamodb_attribute_map,
    validate_forecast_record,
    validate_station_reading,
)

BATCH_WRITE_MAX_ITEMS = 25


class DatabaseError(Exception):
    """Base error for DynamoDB adapter failures."""


class PermissionDeniedError(DatabaseError):
    """Raised on IAM AccessDeniedException."""


class DuplicateRecordError(DatabaseError):
    """Raised on duplicate composite keys or ConditionalCheckFailedException."""


class ThrottlingError(DatabaseError):
    """Raised when DynamoDB throttles write requests."""


class ServiceUnavailableError(DatabaseError):
    """Raised when DynamoDB is unreachable or temporarily unavailable."""


def _extract_error_code(exc: Exception) -> str:
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        err = response.get("Error") or {}
        if isinstance(err, dict) and err.get("Code"):
            return str(err["Code"])
    return type(exc).__name__


def _translate_error(exc: Exception, table_name: str, operation: str) -> DatabaseError:
    """Translate botocore / client exceptions into typed Member 4 database errors."""
    if isinstance(exc, DatabaseError):
        return exc

    code = _extract_error_code(exc)
    msg = str(exc)
    combined = f"{code}: {msg}"

    if "AccessDenied" in combined or "UnauthorizedOperation" in combined:
        return PermissionDeniedError(
            f"Permission denied during {operation} on '{table_name}': {code}"
        )
    if "ConditionalCheckFailed" in combined:
        return DuplicateRecordError(
            f"Record already exists during {operation} on '{table_name}': {code}"
        )
    if (
        "ProvisionedThroughputExceeded" in combined
        or "ThrottlingException" in combined
        or "RequestLimitExceeded" in combined
    ):
        return ThrottlingError(
            f"DynamoDB throttled {operation} on '{table_name}': {code}"
        )
    if (
        "EndpointConnectionError" in combined
        or "ConnectTimeoutError" in combined
        or "ServiceUnavailable" in combined
        or "InternalServerError" in combined
    ):
        return ServiceUnavailableError(
            f"DynamoDB unavailable during {operation} on '{table_name}': {code}"
        )
    return DatabaseError(f"DynamoDB {operation} failed on '{table_name}': {code}")


def _deduplicate_preserve_latest(
    records: List[Dict[str, Any]], pk_field: str, sk_field: str
) -> Tuple[List[Dict[str, Any]], int]:
    """Deduplicate validated records by composite key, keeping the last occurrence."""
    deduped: Dict[Tuple[str, str], Dict[str, Any]] = {}
    duplicates = 0
    for rec in records:
        key = (str(rec[pk_field]), str(rec[sk_field]))
        if key in deduped:
            duplicates += 1
        deduped[key] = rec
    return list(deduped.values()), duplicates


class DynamoDBWriter:
    """Least-privilege DynamoDB writer for AirQualityReadings & AirQualityForecasts."""

    def __init__(
        self,
        region_name: str = "ap-southeast-2",
        *,
        readings_table_name: str = READINGS_TABLE_NAME,
        forecasts_table_name: str = FORECASTS_TABLE_NAME,
        dynamodb_client: Any = None,
        allowed_locations: Optional[Sequence[str]] = None,
        logger: Optional[StructuredJsonLogger] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.region_name = region_name
        self.readings_table_name = readings_table_name
        self.forecasts_table_name = forecasts_table_name
        self._client = dynamodb_client
        self.allowed_locations = allowed_locations
        self._logger = logger
        self._sleep_fn = sleep_fn

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                import boto3  # type: ignore
            except ImportError as exc:
                raise DatabaseError(
                    "boto3 is required when no dynamodb_client is injected."
                ) from exc
            self._client = boto3.client("dynamodb", region_name=self.region_name)
        return self._client

    def _log_info(self, event: str, **metadata: Any) -> None:
        if self._logger is not None:
            self._logger.log_event("INFO", event, status="ok", **metadata)

    def _log_error(self, event: str, exc: Exception, **metadata: Any) -> None:
        if self._logger is not None:
            self._logger.log_error(event, exc, **metadata)

    def _put_single(
        self,
        table_name: str,
        validated: Dict[str, Any],
        *,
        allow_overwrite: bool,
        condition_expression: str,
        expression_attribute_names: Optional[Dict[str, str]] = None,
        event_name: str,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        attr_map = to_dynamodb_attribute_map(validated)
        kwargs: Dict[str, Any] = {
            "TableName": table_name,
            "Item": attr_map,
        }
        if not allow_overwrite:
            kwargs["ConditionExpression"] = condition_expression
            if expression_attribute_names:
                kwargs["ExpressionAttributeNames"] = expression_attribute_names

        try:
            client = self._get_client()
            client.put_item(**kwargs)
        except Exception as exc:
            translated = _translate_error(exc, table_name, "PutItem")
            self._log_error(
                f"{event_name}_failed",
                translated,
                request_id=request_id,
                table_name=table_name,
            )
            raise translated from exc

        self._log_info(
            event_name,
            request_id=request_id,
            table_name=table_name,
            written_count=1,
        )
        return validated

    def put_reading(
        self,
        record: Dict[str, Any],
        *,
        reference_time: Optional[datetime] = None,
        allow_overwrite: bool = True,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Validate and write one observation to AirQualityReadings."""
        validated = validate_station_reading(
            record,
            reference_time=reference_time,
            allowed_locations=self.allowed_locations,
            require_explicit_nulls=True,
        )
        return self._put_single(
            self.readings_table_name,
            validated,
            allow_overwrite=allow_overwrite,
            condition_expression="attribute_not_exists(station_id) AND attribute_not_exists(#ts)",
            expression_attribute_names={"#ts": "timestamp"},
            event_name="reading_written",
            request_id=request_id,
        )

    def put_forecast(
        self,
        record: Dict[str, Any],
        *,
        reference_time: Optional[datetime] = None,
        allow_overwrite: bool = True,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Validate and write one hourly forecast to AirQualityForecasts."""
        validated = validate_forecast_record(
            record,
            reference_time=reference_time,
            allowed_locations=self.allowed_locations,
            require_explicit_nulls=True,
        )
        return self._put_single(
            self.forecasts_table_name,
            validated,
            allow_overwrite=allow_overwrite,
            condition_expression="attribute_not_exists(location_id) AND attribute_not_exists(forecast_time)",
            event_name="forecast_written",
            request_id=request_id,
        )

    def _batch_write(
        self,
        table_name: str,
        validated_records: List[Dict[str, Any]],
        pk_field: str,
        sk_field: str,
        *,
        deduplicate: bool,
        max_retries: int,
        base_backoff_seconds: float,
        event_name: str,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not validated_records:
            return {
                "table_name": table_name,
                "written_count": 0,
                "batch_count": 0,
                "unprocessed_count": 0,
                "duplicate_count": 0,
            }

        duplicate_count = 0
        if deduplicate:
            to_write, duplicate_count = _deduplicate_preserve_latest(
                validated_records, pk_field, sk_field
            )
        else:
            dups = detect_duplicate_keys(validated_records, pk_field, sk_field)
            if dups:
                raise DuplicateRecordError(
                    f"Duplicate composite keys found before BatchWriteItem on '{table_name}': {dups}"
                )
            to_write = validated_records

        client = self._get_client()
        written_count = 0
        batch_count = 0
        unprocessed_count = 0

        for start in range(0, len(to_write), BATCH_WRITE_MAX_ITEMS):
            chunk = to_write[start : start + BATCH_WRITE_MAX_ITEMS]
            pending = [
                {"PutRequest": {"Item": to_dynamodb_attribute_map(item)}}
                for item in chunk
            ]
            batch_count += 1
            attempt = 0

            while pending:
                try:
                    response = client.batch_write_item(RequestItems={table_name: pending})
                except Exception as exc:
                    translated = _translate_error(exc, table_name, "BatchWriteItem")
                    self._log_error(
                        f"{event_name}_failed",
                        translated,
                        request_id=request_id,
                        table_name=table_name,
                        batch_number=batch_count,
                    )
                    raise translated from exc

                unprocessed = (response or {}).get("UnprocessedItems", {}).get(table_name, [])
                written_count += len(pending) - len(unprocessed)
                if not unprocessed:
                    pending = []
                    break

                if attempt >= max_retries:
                    unprocessed_count += len(unprocessed)
                    break

                self._sleep_fn(base_backoff_seconds * (2 ** attempt))
                attempt += 1
                pending = unprocessed

        summary = {
            "table_name": table_name,
            "written_count": written_count,
            "batch_count": batch_count,
            "unprocessed_count": unprocessed_count,
            "duplicate_count": duplicate_count,
        }
        self._log_info(event_name, request_id=request_id, **summary)
        return summary

    def put_readings_batch(
        self,
        records: Sequence[Dict[str, Any]],
        *,
        reference_time: Optional[datetime] = None,
        deduplicate: bool = False,
        max_retries: int = 3,
        base_backoff_seconds: float = 0.05,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Validate and batch-write station readings (<=25 items per API call)."""
        validated = [
            validate_station_reading(
                rec,
                reference_time=reference_time,
                allowed_locations=self.allowed_locations,
                require_explicit_nulls=True,
            )
            for rec in records
        ]
        return self._batch_write(
            self.readings_table_name,
            validated,
            "station_id",
            "timestamp",
            deduplicate=deduplicate,
            max_retries=max_retries,
            base_backoff_seconds=base_backoff_seconds,
            event_name="readings_batch_written",
            request_id=request_id,
        )

    def put_forecasts_batch(
        self,
        records: Sequence[Dict[str, Any]],
        *,
        reference_time: Optional[datetime] = None,
        deduplicate: bool = False,
        max_retries: int = 3,
        base_backoff_seconds: float = 0.05,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Validate and batch-write hourly forecasts (<=25 items per API call)."""
        validated = [
            validate_forecast_record(
                rec,
                reference_time=reference_time,
                allowed_locations=self.allowed_locations,
                require_explicit_nulls=True,
            )
            for rec in records
        ]
        return self._batch_write(
            self.forecasts_table_name,
            validated,
            "location_id",
            "forecast_time",
            deduplicate=deduplicate,
            max_retries=max_retries,
            base_backoff_seconds=base_backoff_seconds,
            event_name="forecasts_batch_written",
            request_id=request_id,
        )


__all__ = [
    "BATCH_WRITE_MAX_ITEMS",
    "DatabaseError",
    "DuplicateRecordError",
    "DynamoDBWriter",
    "PermissionDeniedError",
    "SchemaValidationError",
    "ServiceUnavailableError",
    "ThrottlingError",
]
