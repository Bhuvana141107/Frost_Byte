"""Thin write-side storage adapter for Member 2 (Data Collector).

Does NOT implement external air-quality API calls, EventBridge scheduling, or
fabricated fallback values. Member 2 passes parsed observation/forecast dicts
into this adapter, which validates, deduplicates, writes via DynamoDBWriter
(PutItem / BatchWriteItem only), and logs redacted metadata via CloudWatch JSON.
"""

from __future__ import annotations

from datetime import datetime
import os
from typing import Any, Dict, Optional, Sequence

from infrastructure.cloudwatch.logger import StructuredJsonLogger
from infrastructure.dynamodb.client import (
    DatabaseError,
    DynamoDBWriter,
    SchemaValidationError,
)
from infrastructure.dynamodb.validators import (
    FORECASTS_TABLE_NAME,
    READINGS_TABLE_NAME,
)


class CollectorStorageAdapter:
    """Storage boundary adapter for Member 2's collector Lambda."""

    def __init__(
        self,
        writer: DynamoDBWriter,
        logger: Optional[StructuredJsonLogger] = None,
    ) -> None:
        self.writer = writer
        self.logger = logger

    def _log_validation_error(
        self, event: str, exc: SchemaValidationError, request_id: Optional[str]
    ) -> None:
        if self.logger is not None:
            self.logger.log_error(
                event,
                exc,
                request_id=request_id,
                error_code="ValidationError",
            )

    def save_observation(
        self,
        observation: Dict[str, Any],
        *,
        reference_time: Optional[datetime] = None,
        allow_overwrite: bool = True,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Validate and persist one station observation into AirQualityReadings."""
        try:
            saved = self.writer.put_reading(
                observation,
                reference_time=reference_time,
                allow_overwrite=allow_overwrite,
                request_id=request_id,
            )
        except SchemaValidationError as exc:
            self._log_validation_error("collector_observation_invalid", exc, request_id)
            raise
        return {
            "table_name": self.writer.readings_table_name,
            "station_id": saved["station_id"],
            "timestamp": saved["timestamp"],
            "location": saved["location"],
            "written_count": 1,
        }

    def save_observations_batch(
        self,
        observations: Sequence[Dict[str, Any]],
        *,
        reference_time: Optional[datetime] = None,
        deduplicate: bool = True,
        max_retries: int = 3,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Validate and batch-persist station observations into AirQualityReadings."""
        try:
            summary = self.writer.put_readings_batch(
                observations,
                reference_time=reference_time,
                deduplicate=deduplicate,
                max_retries=max_retries,
                request_id=request_id,
            )
        except SchemaValidationError as exc:
            self._log_validation_error("collector_observations_batch_invalid", exc, request_id)
            raise
        return summary

    def save_hourly_forecasts(
        self,
        forecasts: Sequence[Dict[str, Any]],
        *,
        reference_time: Optional[datetime] = None,
        deduplicate: bool = True,
        max_retries: int = 3,
        request_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Validate and batch-persist hourly forecasts into AirQualityForecasts."""
        try:
            summary = self.writer.put_forecasts_batch(
                forecasts,
                reference_time=reference_time,
                deduplicate=deduplicate,
                max_retries=max_retries,
                request_id=request_id,
            )
        except SchemaValidationError as exc:
            self._log_validation_error("collector_forecasts_batch_invalid", exc, request_id)
            raise
        return summary


def build_collector_adapter_from_env(
    *,
    dynamodb_client: Any = None,
    allowed_locations: Optional[Sequence[str]] = None,
    logger: Optional[StructuredJsonLogger] = None,
) -> CollectorStorageAdapter:
    """Create a CollectorStorageAdapter configured from Lambda environment variables."""
    region = os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-southeast-2"))
    readings_table = os.getenv("DYNAMODB_READINGS_TABLE", READINGS_TABLE_NAME)
    forecasts_table = os.getenv("DYNAMODB_FORECASTS_TABLE", FORECASTS_TABLE_NAME)
    resolved_logger = logger or StructuredJsonLogger(service="clear-air-window-collector")
    writer = DynamoDBWriter(
        region_name=region,
        readings_table_name=readings_table,
        forecasts_table_name=forecasts_table,
        dynamodb_client=dynamodb_client,
        allowed_locations=allowed_locations,
        logger=resolved_logger,
    )
    return CollectorStorageAdapter(writer=writer, logger=resolved_logger)


__all__ = [
    "CollectorStorageAdapter",
    "DatabaseError",
    "SchemaValidationError",
    "build_collector_adapter_from_env",
]
