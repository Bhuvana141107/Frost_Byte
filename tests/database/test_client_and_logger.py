"""Targeted local unit tests for DynamoDBWriter, StructuredJsonLogger, and alarm alignment.

Uses local fake/mock low-level DynamoDB clients only — does NOT connect to AWS.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import unittest

from infrastructure.cloudwatch.logger import StructuredJsonLogger, sanitize_message
from infrastructure.dynamodb.client import (
    BATCH_WRITE_MAX_ITEMS,
    DatabaseError,
    DuplicateRecordError,
    DynamoDBWriter,
    PermissionDeniedError,
    SchemaValidationError,
    ServiceUnavailableError,
    ThrottlingError,
)
from infrastructure.dynamodb.validators import redact_log_record

REPO_ROOT = Path(__file__).resolve().parents[2]
REF_TIME = datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc)


class _SimulatedClientError(Exception):
    """Minimal botocore ClientError double carrying response.Error.Code."""

    def __init__(self, code: str, message: str = "simulated failure") -> None:
        super().__init__(f"{code}: {message}")
        self.response = {"Error": {"Code": code, "Message": message}}


class _FakeLowLevelDynamoClient:
    """In-memory mock matching boto3.client('dynamodb') PutItem / BatchWriteItem."""

    def __init__(
        self,
        *,
        error_to_raise: Exception | None = None,
        unprocessed_once: int = 0,
        always_unprocessed: int = 0,
    ) -> None:
        self.put_calls: list[dict] = []
        self.batch_calls: list[dict] = []
        self.error_to_raise = error_to_raise
        self._unprocessed_once = unprocessed_once
        self._always_unprocessed = always_unprocessed
        self._stored: dict[tuple[str, str, str], dict] = {}

    def _key_for(self, table_name: str, item: dict) -> tuple[str, str, str]:
        if table_name == "AirQualityReadings":
            return (table_name, item["station_id"]["S"], item["timestamp"]["S"])
        return (table_name, item["location_id"]["S"], item["forecast_time"]["S"])

    def put_item(self, **kwargs):
        self.put_calls.append(kwargs)
        if self.error_to_raise is not None:
            raise self.error_to_raise
        key = self._key_for(kwargs["TableName"], kwargs["Item"])
        cond = kwargs.get("ConditionExpression") or ""
        if "attribute_not_exists" in cond and key in self._stored:
            raise _SimulatedClientError("ConditionalCheckFailedException", "item exists")
        self._stored[key] = kwargs["Item"]
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def batch_write_item(self, **kwargs):
        self.batch_calls.append(kwargs)
        if self.error_to_raise is not None:
            raise self.error_to_raise
        unprocessed: dict[str, list[dict]] = {}
        for table_name, reqs in kwargs["RequestItems"].items():
            leftover: list[dict] = []
            if self._unprocessed_once > 0:
                take = min(self._unprocessed_once, len(reqs))
                leftover = reqs[:take]
                to_store = reqs[take:]
                self._unprocessed_once = 0
            elif self._always_unprocessed > 0:
                take = min(self._always_unprocessed, len(reqs))
                leftover = reqs[:take]
                to_store = reqs[take:]
            else:
                to_store = reqs

            for req in to_store:
                item = req["PutRequest"]["Item"]
                self._stored[self._key_for(table_name, item)] = item
            if leftover:
                unprocessed[table_name] = leftover

        return {"UnprocessedItems": unprocessed}


class TestDynamoDBWriterAndLogger(unittest.TestCase):
    def _make_logger(self, level: str = "INFO") -> tuple[StructuredJsonLogger, io.StringIO]:
        buf = io.StringIO()
        return StructuredJsonLogger("collector-test", level=level, stream=buf), buf

    def test_put_reading_overwrite_and_insert_only(self) -> None:
        client = _FakeLowLevelDynamoClient()
        logger, buf = self._make_logger()
        writer = DynamoDBWriter(
            "ap-southeast-2",
            dynamodb_client=client,
            allowed_locations=("Chennai", "Ground A"),
            logger=logger,
        )
        base = {
            "station_id": "ST001",
            "timestamp": "2026-12-19T05:50:00Z",
            "station_name": "Chennai Central",
            "location": "Chennai",
            "lat": 13.0827,
            "lon": 80.2707,
            "aqi": None,
            "pm25": 45.0,
            "pm10": 78.0,
        }
        writer.put_reading(base, reference_time=REF_TIME, request_id="req-1")
        stored_item = client.put_calls[0]["Item"]
        self.assertEqual(stored_item["aqi"], {"NULL": True})
        self.assertEqual(stored_item["pm25"], {"N": "45.0"})

        # Insert-only rejects duplicate
        with self.assertRaises(DuplicateRecordError):
            writer.put_reading(base, reference_time=REF_TIME, allow_overwrite=False, request_id="req-2")

        # Overwrite succeeds
        updated = dict(base, aqi=112)
        writer.put_reading(updated, reference_time=REF_TIME, allow_overwrite=True, request_id="req-3")
        self.assertEqual(len(client.put_calls), 3)

        lines = [json.loads(line) for line in buf.getvalue().strip().splitlines()]
        self.assertEqual(lines[0]["request_id"], "req-1")
        self.assertEqual(lines[0]["event"], "reading_written")
        self.assertEqual(lines[1]["level"], "ERROR")
        self.assertEqual(lines[1]["error_type"], "DuplicateRecordError")

    def test_put_forecast_insert_only_and_null_handling(self) -> None:
        client = _FakeLowLevelDynamoClient()
        writer = DynamoDBWriter("ap-southeast-2", dynamodb_client=client)
        rec = {
            "location_id": "Ground A",
            "forecast_time": "2026-12-19T09:00:00Z",
            "predicted_aqi": None,
            "updated_at": "2026-12-19T05:55:00Z",
        }
        writer.put_forecast(rec, reference_time=REF_TIME, allow_overwrite=False)
        self.assertEqual(client.put_calls[0]["Item"]["predicted_aqi"], {"NULL": True})
        with self.assertRaises(DuplicateRecordError):
            writer.put_forecast(rec, reference_time=REF_TIME, allow_overwrite=False)

    def test_validation_error_never_calls_dynamodb(self) -> None:
        client = _FakeLowLevelDynamoClient()
        writer = DynamoDBWriter("ap-southeast-2", dynamodb_client=client)
        with self.assertRaises(SchemaValidationError):
            writer.put_reading(
                {"station_id": "ST1", "timestamp": "2026-12-19T05:50:00", "location": "Chennai"},
                reference_time=REF_TIME,
            )
        self.assertEqual(len(client.put_calls), 0)

    def test_batch_chunks_over_25_items(self) -> None:
        client = _FakeLowLevelDynamoClient()
        writer = DynamoDBWriter("ap-southeast-2", dynamodb_client=client)
        records = [
            {
                "station_id": f"ST{i:03d}",
                "timestamp": "2026-12-19T05:50:00Z",
                "location": "Chennai",
                "aqi": 100 + i,
            }
            for i in range(30)
        ]
        summary = writer.put_readings_batch(records, reference_time=REF_TIME)
        self.assertEqual(BATCH_WRITE_MAX_ITEMS, 25)
        self.assertEqual(len(client.batch_calls), 2)
        self.assertEqual(len(client.batch_calls[0]["RequestItems"]["AirQualityReadings"]), 25)
        self.assertEqual(len(client.batch_calls[1]["RequestItems"]["AirQualityReadings"]), 5)
        self.assertEqual(summary["written_count"], 30)
        self.assertEqual(summary["batch_count"], 2)
        self.assertEqual(summary["unprocessed_count"], 0)
        self.assertEqual(summary["duplicate_count"], 0)

    def test_batch_duplicate_rejection_and_explicit_deduplication(self) -> None:
        client = _FakeLowLevelDynamoClient()
        writer = DynamoDBWriter("ap-southeast-2", dynamodb_client=client)
        dup_records = [
            {
                "location_id": "Ground A",
                "forecast_time": "2026-12-19T08:00:00Z",
                "predicted_aqi": 120,
                "updated_at": "2026-12-19T05:50:00Z",
            },
            {
                "location_id": "Ground A",
                "forecast_time": "2026-12-19T08:00:00Z",
                "predicted_aqi": 105,
                "updated_at": "2026-12-19T05:55:00Z",
            },
        ]
        with self.assertRaises(DuplicateRecordError):
            writer.put_forecasts_batch(dup_records, reference_time=REF_TIME, deduplicate=False)
        self.assertEqual(len(client.batch_calls), 0)

        summary = writer.put_forecasts_batch(dup_records, reference_time=REF_TIME, deduplicate=True)
        self.assertEqual(summary["written_count"], 1)
        self.assertEqual(summary["duplicate_count"], 1)
        stored = client._stored[("AirQualityForecasts", "Ground A", "2026-12-19T08:00:00Z")]
        self.assertEqual(stored["predicted_aqi"], {"N": "105"})

    def test_batch_retries_unprocessed_items_and_reports_exhaustion(self) -> None:
        sleeps: list[float] = []
        client_recover = _FakeLowLevelDynamoClient(unprocessed_once=2)
        writer_recover = DynamoDBWriter(
            "ap-southeast-2", dynamodb_client=client_recover, sleep_fn=sleeps.append
        )
        base_dt = datetime(2026, 12, 19, 5, 0, 0, tzinfo=timezone.utc)
        records = [
            {
                "station_id": "ST001",
                "timestamp": (base_dt + timedelta(minutes=i)).isoformat().replace("+00:00", "Z"),
                "location": "Chennai",
                "aqi": 90 + i,
            }
            for i in range(4)
        ]
        summary = writer_recover.put_readings_batch(records, reference_time=REF_TIME)
        self.assertEqual(summary["written_count"], 4)
        self.assertEqual(summary["unprocessed_count"], 0)
        self.assertEqual(len(sleeps), 1)

        sleeps_exhaust: list[float] = []
        client_stuck = _FakeLowLevelDynamoClient(always_unprocessed=1)
        writer_stuck = DynamoDBWriter(
            "ap-southeast-2", dynamodb_client=client_stuck, sleep_fn=sleeps_exhaust.append
        )
        summary_stuck = writer_stuck.put_readings_batch(
            records[:2], reference_time=REF_TIME, max_retries=2
        )
        self.assertEqual(summary_stuck["written_count"], 1)
        self.assertEqual(summary_stuck["unprocessed_count"], 1)
        self.assertEqual(len(sleeps_exhaust), 2)

    def test_error_translation_for_aws_failure_modes(self) -> None:
        cases = [
            (_SimulatedClientError("AccessDeniedException"), PermissionDeniedError),
            (_SimulatedClientError("ProvisionedThroughputExceededException"), ThrottlingError),
            (_SimulatedClientError("ThrottlingException"), ThrottlingError),
            (_SimulatedClientError("EndpointConnectionError"), ServiceUnavailableError),
            (_SimulatedClientError("ServiceUnavailable"), ServiceUnavailableError),
            (_SimulatedClientError("ConditionalCheckFailedException"), DuplicateRecordError),
            (_SimulatedClientError("UnknownError"), DatabaseError),
        ]
        rec = {"station_id": "ST001", "timestamp": "2026-12-19T05:50:00Z", "location": "Chennai"}
        for err, expected_cls in cases:
            with self.subTest(error=str(err)):
                client = _FakeLowLevelDynamoClient(error_to_raise=err)
                writer = DynamoDBWriter("ap-southeast-2", dynamodb_client=client)
                with self.assertRaises(expected_cls):
                    writer.put_reading(rec, reference_time=REF_TIME)

    def test_recursive_list_redaction_and_structured_logger(self) -> None:
        nested = {
            "event": "sync",
            "items": [
                {"station_id": "ST001", "api_key": "secret-1"},
                [{"Authorization": "Bearer abc.def.ghi"}, {"token": "tok-2"}],
            ],
            "tuple_meta": ({"AWS_SESSION_TOKEN": "sess-secret"},),
        }
        redacted = redact_log_record(nested)
        self.assertEqual(redacted["items"][0]["station_id"], "ST001")
        self.assertEqual(redacted["items"][0]["api_key"], "[REDACTED]")
        self.assertEqual(redacted["items"][1][0]["Authorization"], "[REDACTED]")
        self.assertEqual(redacted["items"][1][1]["token"], "[REDACTED]")
        self.assertEqual(redacted["tuple_meta"][0]["AWS_SESSION_TOKEN"], "[REDACTED]")

        logger, buf = self._make_logger(level="INFO")
        self.assertIsNone(logger.log_event("DEBUG", "suppressed_debug"))
        fake_access_key = "AKIA" + "TESTKEY012345678"
        emitted = logger.log_error(
            "external_fetch_failed",
            RuntimeError(f"Failed with Bearer supersecrettoken and key {fake_access_key}"),
            request_id="req-99",
            headers=[{"X-Api-Key": "secret-key"}],
        )
        self.assertIsNotNone(emitted)
        lines = buf.getvalue().strip().splitlines()
        self.assertEqual(len(lines), 1)
        parsed = json.loads(lines[0])
        for req_key in ("timestamp", "level", "service", "request_id", "event", "status"):
            self.assertIn(req_key, parsed)
        self.assertTrue(parsed["timestamp"].endswith("Z"))
        self.assertEqual(parsed["headers"][0]["X-Api-Key"], "[REDACTED]")
        self.assertNotIn("supersecrettoken", parsed["error_message"])
        self.assertNotIn(fake_access_key, parsed["error_message"])
        self.assertEqual(
            sanitize_message("api_key=mysecretvalue"),
            "[REDACTED]",
        )

    def test_collector_write_errors_alarm_and_logging_config_alignment(self) -> None:
        cfn = json.loads(
            (REPO_ROOT / "infrastructure/templates/clear-air-window-infra.template.json").read_text(
                encoding="utf-8"
            )
        )
        logging_cfg = json.loads(
            (REPO_ROOT / "infrastructure/cloudwatch/logging-config.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertIn("CollectorWriteErrorsAlarm", cfn["Resources"])
        alarm = cfn["Resources"]["CollectorWriteErrorsAlarm"]
        self.assertEqual(alarm["Condition"], "ShouldCreateAlarms")
        self.assertEqual(alarm["Properties"]["Namespace"], "ClearAirWindow/Application")
        self.assertEqual(alarm["Properties"]["MetricName"], {"Fn::Sub": "CollectorWriteErrors-${Environment}"})

        # Ensure logging-config.json metric names match CloudFormation metric filters exactly
        cfg_metrics = {mf["metricName"] for mf in logging_cfg["metricFilters"]}
        cfn_metrics = {
            cfn["Resources"]["ApiRepositoryErrorMetricFilter"]["Properties"]["MetricTransformations"][0]["MetricName"]["Fn::Sub"],
            cfn["Resources"]["CollectorWriteErrorMetricFilter"]["Properties"]["MetricTransformations"][0]["MetricName"]["Fn::Sub"],
        }
        self.assertEqual(cfg_metrics, cfn_metrics)

        # Total alarms in master template should remain within CloudWatch's 10 free-tier alarms
        alarm_count = sum(1 for r in cfn["Resources"].values() if r["Type"] == "AWS::CloudWatch::Alarm")
        self.assertEqual(alarm_count, 8)
        self.assertLessEqual(alarm_count, 10)


if __name__ == "__main__":
    unittest.main()
