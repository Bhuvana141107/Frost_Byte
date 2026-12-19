from decimal import Decimal
import logging
import math
import time

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from .forecast_collector import deduplicate_forecasts
from .openaq_collector import deduplicate_observations
from .validation import validate_forecast_record, validate_observation_record

logger = logging.getLogger(__name__)

MAX_BATCH_SIZE = 25
MAX_BATCH_RETRIES = 5
BASE_BACKOFF_SECONDS = 0.25


def _convert_numbers(value):
    """Convert floats to Decimal for DynamoDB while preserving explicit nulls."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            logger.warning("Replacing non-finite float %r with None for DynamoDB compatibility", value)
            return None
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _convert_numbers(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_convert_numbers(v) for v in value]
    return value


def _extract_error_code(exc):
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        error = response.get("Error")
        if isinstance(error, dict):
            return error.get("Code")
    return None


class DynamoWriter:
    def __init__(
        self,
        region_name,
        observations_table,
        forecasts_table,
        dynamodb_resource=None,
        max_retries=MAX_BATCH_RETRIES,
        sleep_fn=time.sleep,
    ):
        self.region_name = region_name
        self.observations_table_name = observations_table
        self.forecasts_table_name = forecasts_table
        self.max_retries = max_retries
        self._sleep = sleep_fn

        self.dynamodb = dynamodb_resource or boto3.resource("dynamodb", region_name=region_name)
        self.observations = self.dynamodb.Table(observations_table)
        self.forecasts = self.dynamodb.Table(forecasts_table)

    def put_observation(self, record, overwrite=False):
        """Write one observation item to AirQualityReadings.

        When overwrite is False (default), uses a conditional put so repeated
        runs do not overwrite an existing (station_id, timestamp) record.
        Returns True if written, False if skipped as an existing duplicate.
        """
        validate_observation_record(record)
        item = _convert_numbers(record)

        kwargs = {"Item": item}
        if not overwrite:
            kwargs["ConditionExpression"] = "attribute_not_exists(station_id) AND attribute_not_exists(#ts)"
            kwargs["ExpressionAttributeNames"] = {"#ts": "timestamp"}

        try:
            self.observations.put_item(**kwargs)
            return True
        except ClientError as exc:
            error_code = _extract_error_code(exc)
            if not overwrite and error_code == "ConditionalCheckFailedException":
                logger.info(
                    "Skipping duplicate observation for station_id=%s timestamp=%s",
                    record["station_id"],
                    record["timestamp"],
                )
                return False
            logger.error(
                "DynamoDB put_item failed for table=%s station_id=%s timestamp=%s code=%s: %s",
                self.observations_table_name,
                record["station_id"],
                record["timestamp"],
                error_code,
                exc,
            )
            raise
        except BotoCoreError as exc:
            logger.error(
                "DynamoDB connection/core error on put_item for table=%s: %s",
                self.observations_table_name,
                exc,
            )
            raise

    def _batch_write_with_retries(self, table_name, records):
        """Write records in batches of up to 25 with UnprocessedItems retries."""
        total_written = 0

        for start in range(0, len(records), MAX_BATCH_SIZE):
            chunk = records[start:start + MAX_BATCH_SIZE]
            request_items = {
                table_name: [{"PutRequest": {"Item": _convert_numbers(rec)}} for rec in chunk]
            }

            attempt = 0
            while request_items:
                try:
                    response = self.dynamodb.batch_write_item(RequestItems=request_items)
                except (ClientError, BotoCoreError) as exc:
                    error_code = _extract_error_code(exc)
                    logger.error(
                        "DynamoDB batch_write_item failed for table=%s batch_size=%d code=%s: %s",
                        table_name,
                        sum(len(v) for v in request_items.values()),
                        error_code,
                        exc,
                    )
                    raise

                unprocessed = (response or {}).get("UnprocessedItems") or {}
                unprocessed_for_table = unprocessed.get(table_name) or []
                submitted_count = len(request_items.get(table_name) or [])
                total_written += max(0, submitted_count - len(unprocessed_for_table))

                if not unprocessed_for_table:
                    break

                attempt += 1
                if attempt > self.max_retries:
                    logger.error(
                        "DynamoDB batch_write_item exceeded max retries (%d) for table=%s; "
                        "%d item(s) remain unprocessed.",
                        self.max_retries,
                        table_name,
                        len(unprocessed_for_table),
                    )
                    raise RuntimeError(
                        f"DynamoDB batch_write_item left {len(unprocessed_for_table)} "
                        f"unprocessed item(s) in {table_name} after {self.max_retries} retries"
                    )

                delay = BASE_BACKOFF_SECONDS * (2 ** (attempt - 1))
                logger.warning(
                    "Retrying %d unprocessed item(s) for table=%s (attempt %d/%d, backoff=%.2fs)",
                    len(unprocessed_for_table),
                    table_name,
                    attempt,
                    self.max_retries,
                    delay,
                )
                self._sleep(delay)
                request_items = {table_name: unprocessed_for_table}

        return total_written

    def put_observations(self, records):
        """Deduplicate and batch-write observation items to AirQualityReadings."""
        if not records:
            return 0
        for record in records:
            validate_observation_record(record)
        deduped = deduplicate_observations(records)
        return self._batch_write_with_retries(self.observations_table_name, deduped)

    def put_forecasts(self, records):
        """Deduplicate and batch-write forecast items to AirQualityForecasts."""
        if not records:
            return 0
        for record in records:
            validate_forecast_record(record)
        deduped = deduplicate_forecasts(records)
        return self._batch_write_with_retries(self.forecasts_table_name, deduped)
