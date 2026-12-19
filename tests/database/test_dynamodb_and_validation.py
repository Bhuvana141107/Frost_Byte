"""Automated database, schema validation, IAM, and CloudFormation tests (Member 4).

Covers required scenarios 1-12 offline using a faithful DynamoDB simulator.
These are LOCAL tests only — they do NOT verify live AWS deployment.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import unittest

from infrastructure.dynamodb.validators import (
    SchemaValidationError,
    detect_duplicate_keys,
    from_dynamodb_attribute_map,
    redact_log_record,
    to_dynamodb_attribute_map,
    validate_forecast_record,
    validate_station_reading,
)
from tests.database.fake_dynamodb import (
    FakeDynamoTable,
    SimulatedAccessDeniedError,
    SimulatedConditionalCheckFailedError,
    SimulatedServiceUnavailableError,
    SimulatedValidationError,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
REF_TIME = datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc)
ALLOWED_LOCATIONS = ("Chennai", "Ground A")


class TestDatabaseAndValidation(unittest.TestCase):
    def _readings_table(self, **kwargs) -> FakeDynamoTable:
        return FakeDynamoTable("AirQualityReadings", "station_id", "timestamp", **kwargs)

    def _forecasts_table(self, **kwargs) -> FakeDynamoTable:
        return FakeDynamoTable("AirQualityForecasts", "location_id", "forecast_time", **kwargs)

    # Scenario 1: Empty DynamoDB tables
    def test_01_empty_dynamodb_tables(self) -> None:
        readings = self._readings_table()
        forecasts = self._forecasts_table()
        self.assertEqual(readings.scan()["Items"], [])
        self.assertEqual(
            forecasts.query(KeyConditionExpression={"Key": "location_id", "Eq": "Chennai"})["Items"],
            [],
        )

    # Scenario 2: Valid observation writes
    def test_02_valid_observation_write(self) -> None:
        table = self._readings_table()
        validated = validate_station_reading(
            {
                "station_id": "ST001",
                "timestamp": "2026-12-19T05:50:00Z",
                "station_name": "Chennai Central Station",
                "location": "Chennai",
                "lat": 13.0827,
                "lon": 80.2707,
                "aqi": 112,
                "pm25": 45.0,
                "pm10": 78.0,
            },
            reference_time=REF_TIME,
            allowed_locations=ALLOWED_LOCATIONS,
        )
        table.put_item(Item=validated)
        raw = table.get_raw_item("ST001", "2026-12-19T05:50:00Z")
        self.assertIsNotNone(raw)
        assert raw is not None
        self.assertEqual(raw["station_id"], {"S": "ST001"})
        self.assertEqual(raw["aqi"], {"N": "112"})
        self.assertEqual(raw["lat"], {"N": "13.0827"})
        self.assertEqual(raw["pm25"], {"N": "45.0"})

    # Scenario 3: Valid forecast writes
    def test_03_valid_forecast_write(self) -> None:
        table = self._forecasts_table()
        validated = validate_forecast_record(
            {
                "location_id": "Ground A",
                "forecast_time": "2026-12-19T09:00:00+00:00",
                "predicted_aqi": 110,
                "pm25": 42.5,
                "pm10": 72.0,
                "updated_at": "2026-12-19T05:55:00Z",
            },
            reference_time=REF_TIME,
            allowed_locations=ALLOWED_LOCATIONS,
        )
        self.assertEqual(validated["forecast_time"], "2026-12-19T09:00:00Z")
        table.put_item(Item=validated)
        res = table.query(KeyConditionExpression={"Key": "location_id", "Eq": "Ground A"})
        self.assertEqual(len(res["Items"]), 1)
        self.assertEqual(res["Items"][0]["predicted_aqi"], Decimal("110"))
        self.assertEqual(res["Items"][0]["updated_at"], "2026-12-19T05:55:00Z")

    # Scenario 4: Missing optional attributes
    def test_04_missing_optional_attributes_become_explicit_nulls(self) -> None:
        validated = validate_station_reading(
            {
                "station_id": "ST010",
                "timestamp": "2026-12-19T05:45:00Z",
                "location": "Chennai",
            },
            reference_time=REF_TIME,
        )
        for field in ("station_name", "lat", "lon", "aqi", "pm25", "pm10"):
            self.assertIn(field, validated)
            self.assertIsNone(validated[field])

    # Scenario 5: Explicit null measurements preserved as DynamoDB NULL (never 0)
    def test_05_explicit_null_measurements_preserved(self) -> None:
        table = self._readings_table()
        validated = validate_station_reading(
            {
                "station_id": "ST003",
                "timestamp": "2026-12-19T05:50:00Z",
                "station_name": "Guindy Ground Station",
                "location": "Chennai",
                "lat": 13.0067,
                "lon": 80.2206,
                "aqi": None,
                "pm25": None,
                "pm10": 64.0,
            },
            reference_time=REF_TIME,
        )
        table.put_item(Item=validated)
        raw = table.get_raw_item("ST003", "2026-12-19T05:50:00Z")
        assert raw is not None
        self.assertEqual(raw["aqi"], {"NULL": True})
        self.assertEqual(raw["pm25"], {"NULL": True})
        decoded = from_dynamodb_attribute_map(raw)
        self.assertIsNone(decoded["aqi"])
        self.assertIsNone(decoded["pm25"])
        self.assertNotEqual(decoded["aqi"], 0)

    # Scenario 6: Invalid timestamps rejected
    def test_06_invalid_timestamps_rejected(self) -> None:
        bad_timestamps = [
            "",
            "2026-12-19 05:50:00",        # space separator, no timezone
            "2026-12-19T05:50:00",        # naive timestamp
            "2026-12-19T11:20:00+05:30",  # non-UTC offset
            "2026-13-40T99:00:00Z",       # impossible date/time
            "2026-12-19T09:00:00Z",       # future beyond 5m skew
        ]
        for bad_ts in bad_timestamps:
            with self.subTest(timestamp=bad_ts):
                with self.assertRaises(SchemaValidationError):
                    validate_station_reading(
                        {
                            "station_id": "ST001",
                            "timestamp": bad_ts,
                            "location": "Chennai",
                        },
                        reference_time=REF_TIME,
                    )

        # Future updated_at rejected for forecasts
        with self.assertRaises(SchemaValidationError):
            validate_forecast_record(
                {
                    "location_id": "Chennai",
                    "forecast_time": "2026-12-19T08:00:00Z",
                    "updated_at": "2026-12-19T07:00:00Z",
                },
                reference_time=REF_TIME,
            )

    # Scenario 7: Duplicate composite key behaviour
    def test_07_duplicate_records_behavior(self) -> None:
        table = self._readings_table()
        first = validate_station_reading(
            {
                "station_id": "ST001",
                "timestamp": "2026-12-19T05:00:00Z",
                "location": "Chennai",
                "aqi": 100,
            },
            reference_time=REF_TIME,
        )
        updated = validate_station_reading(
            {
                "station_id": "ST001",
                "timestamp": "2026-12-19T05:00:00Z",
                "location": "Chennai",
                "aqi": 118,
            },
            reference_time=REF_TIME,
        )
        table.put_item(Item=first)
        # Default PutItem overwrites idempotently
        table.put_item(Item=updated)
        items = table.scan()["Items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["aqi"], Decimal("118"))

        # Insert-only ConditionExpression rejects duplicate
        with self.assertRaises(SimulatedConditionalCheckFailedError):
            table.put_item(
                Item=updated,
                ConditionExpression="attribute_not_exists(station_id) AND attribute_not_exists(#ts)",
            )

        # Duplicate detection helper & BatchWriteItem rejection
        self.assertEqual(
            detect_duplicate_keys([first, updated], "station_id", "timestamp"),
            [("ST001", "2026-12-19T05:00:00Z")],
        )
        with self.assertRaises(SimulatedValidationError):
            table.batch_write_item([first, updated])

    # Scenario 8: Incorrect location IDs
    def test_08_incorrect_location_ids_rejected(self) -> None:
        for bad_loc in ("", "   ", None, 123):
            with self.subTest(location_id=bad_loc):
                with self.assertRaises(SchemaValidationError):
                    validate_forecast_record(
                        {
                            "location_id": bad_loc,
                            "forecast_time": "2026-12-19T08:00:00Z",
                            "updated_at": "2026-12-19T05:50:00Z",
                        },
                        reference_time=REF_TIME,
                    )

        # Case mismatch hint against exact DynamoDB partition key registry
        with self.assertRaisesRegex(SchemaValidationError, "exact case 'Ground A'"):
            validate_forecast_record(
                {
                    "location_id": "ground a",
                    "forecast_time": "2026-12-19T08:00:00Z",
                    "updated_at": "2026-12-19T05:50:00Z",
                },
                reference_time=REF_TIME,
                allowed_locations=ALLOWED_LOCATIONS,
            )

    # Scenario 9: Missing AQI preserved as null in both tables
    def test_09_missing_aqi_preserved_as_null(self) -> None:
        forecast = validate_forecast_record(
            {
                "location_id": "Chennai",
                "forecast_time": "2026-12-19T08:00:00Z",
                "pm25": 40.0,
                "updated_at": "2026-12-19T05:55:00Z",
            },
            reference_time=REF_TIME,
        )
        self.assertIn("predicted_aqi", forecast)
        self.assertIsNone(forecast["predicted_aqi"])
        encoded = to_dynamodb_attribute_map(forecast)
        self.assertEqual(encoded["predicted_aqi"], {"NULL": True})

    # Scenario 10: Incorrect attribute data types rejected
    def test_10_incorrect_attribute_data_types_rejected(self) -> None:
        invalid_records = [
            {"station_id": 123, "timestamp": "2026-12-19T05:00:00Z", "location": "Chennai"},
            {"station_id": "ST1", "timestamp": "2026-12-19T05:00:00Z", "location": "Chennai", "aqi": "112"},
            {"station_id": "ST1", "timestamp": "2026-12-19T05:00:00Z", "location": "Chennai", "aqi": True},
            {"station_id": "ST1", "timestamp": "2026-12-19T05:00:00Z", "location": "Chennai", "aqi": -5},
            {"station_id": "ST1", "timestamp": "2026-12-19T05:00:00Z", "location": "Chennai", "pm25": float("nan")},
            {"station_id": "ST1", "timestamp": "2026-12-19T05:00:00Z", "location": "Chennai", "lat": 95.0},
            {"station_id": "ST1", "timestamp": "2026-12-19T05:00:00Z", "location": "Chennai", "lon": 185.0},
        ]
        for rec in invalid_records:
            with self.subTest(record=rec):
                with self.assertRaises(SchemaValidationError):
                    validate_station_reading(rec, reference_time=REF_TIME)

    # Scenario 11: Insufficient IAM permissions enforced
    def test_11_insufficient_iam_permissions(self) -> None:
        collector_policy = json.loads(
            (REPO_ROOT / "infrastructure/iam/collector-lambda-policy.json").read_text(encoding="utf-8")
        )
        api_policy = json.loads(
            (REPO_ROOT / "infrastructure/iam/api-lambda-policy.json").read_text(encoding="utf-8")
        )
        collector_actions = set(collector_policy["Statement"][0]["Action"])
        api_actions = set(api_policy["Statement"][0]["Action"])

        self.assertEqual(collector_actions, {"dynamodb:PutItem", "dynamodb:BatchWriteItem"})
        self.assertEqual(api_actions, {"dynamodb:Scan", "dynamodb:Query"})

        # Simulate Collector attempting Scan (denied)
        collector_table = self._readings_table(allowed_actions=collector_actions)
        with self.assertRaises(SimulatedAccessDeniedError):
            collector_table.scan()

        # Simulate API attempting PutItem (denied)
        api_table = self._readings_table(allowed_actions=api_actions)
        with self.assertRaises(SimulatedAccessDeniedError):
            api_table.put_item(
                Item={"station_id": "ST001", "timestamp": "2026-12-19T05:00:00Z", "location": "Chennai"}
            )

    # Scenario 12: DynamoDB unavailable
    def test_12_dynamodb_unavailable(self) -> None:
        readings = self._readings_table(unavailable=True)
        with self.assertRaises(SimulatedServiceUnavailableError):
            readings.put_item(
                Item={"station_id": "ST001", "timestamp": "2026-12-19T05:00:00Z", "location": "Chennai"}
            )
        with self.assertRaises(SimulatedServiceUnavailableError):
            readings.scan()

    # Bonus: CloudFormation template, least-privilege & secret redaction checks
    def test_cloudformation_template_and_redaction(self) -> None:
        import re

        cfn = json.loads(
            (REPO_ROOT / "infrastructure/templates/clear-air-window-infra.template.json").read_text(
                encoding="utf-8"
            )
        )
        params_file = json.loads(
            (REPO_ROOT / "infrastructure/templates/parameters.ap-southeast-2.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(cfn["Parameters"]["ReadingsTableName"]["Default"], "AirQualityReadings")
        self.assertEqual(cfn["Parameters"]["ForecastsTableName"]["Default"], "AirQualityForecasts")
        self.assertEqual(cfn["Parameters"]["TargetRegion"]["Default"], "ap-southeast-2")
        self.assertEqual(cfn["Parameters"]["CreateLocationIndex"]["Default"], "false")
        self.assertEqual(cfn["Parameters"]["BillingMode"]["Default"], "PAY_PER_REQUEST")

        # Verify exact DynamoDB KeySchemas and String attribute types
        readings_props = cfn["Resources"]["AirQualityReadingsTable"]["Properties"]
        self.assertEqual(
            readings_props["KeySchema"],
            [
                {"AttributeName": "station_id", "KeyType": "HASH"},
                {"AttributeName": "timestamp", "KeyType": "RANGE"},
            ],
        )
        self.assertIn({"AttributeName": "station_id", "AttributeType": "S"}, readings_props["AttributeDefinitions"])
        self.assertIn({"AttributeName": "timestamp", "AttributeType": "S"}, readings_props["AttributeDefinitions"])
        self.assertEqual(readings_props["GlobalSecondaryIndexes"]["Fn::If"][0], "ShouldCreateLocationIndex")

        forecasts_props = cfn["Resources"]["AirQualityForecastsTable"]["Properties"]
        self.assertEqual(
            forecasts_props["KeySchema"],
            [
                {"AttributeName": "location_id", "KeyType": "HASH"},
                {"AttributeName": "forecast_time", "KeyType": "RANGE"},
            ],
        )
        self.assertIn({"AttributeName": "location_id", "AttributeType": "S"}, forecasts_props["AttributeDefinitions"])
        self.assertIn({"AttributeName": "forecast_time", "AttributeType": "S"}, forecasts_props["AttributeDefinitions"])

        for logical_id in ("AirQualityReadingsTable", "AirQualityForecastsTable"):
            res = cfn["Resources"][logical_id]
            self.assertEqual(res["DeletionPolicy"], "Retain")
            self.assertTrue(res["Properties"]["SSESpecification"]["SSEEnabled"])

        # Verify all Ref, Fn::GetAtt, Condition, Fn::Sub refs resolve cleanly & no double ':*' bug
        known_refs = (
            set(cfn["Parameters"])
            | set(cfn["Resources"])
            | {"AWS::Region", "AWS::AccountId", "AWS::NoValue", "AWS::StackName"}
        )

        def _audit_refs(node):
            if isinstance(node, dict):
                if "Ref" in node and isinstance(node["Ref"], str):
                    self.assertIn(node["Ref"], known_refs)
                if "Condition" in node and isinstance(node["Condition"], str):
                    self.assertIn(node["Condition"], cfn["Conditions"])
                if "Fn::GetAtt" in node and isinstance(node["Fn::GetAtt"], list):
                    self.assertIn(node["Fn::GetAtt"][0], cfn["Resources"])
                if "Fn::Sub" in node and isinstance(node["Fn::Sub"], str):
                    self.assertNotRegex(node["Fn::Sub"], r"LogGroup\.Arn\}:\*")
                    for var in re.findall(r"\$\{([^}]+)\}", node["Fn::Sub"]):
                        self.assertIn(var.split(".")[0], known_refs)
                for val in node.values():
                    _audit_refs(val)
            elif isinstance(node, list):
                for item in node:
                    _audit_refs(item)

        _audit_refs(cfn)

        # Verify parameter file values match template definitions and AllowedValues
        for entry in params_file:
            key = entry["ParameterKey"]
            val = entry["ParameterValue"]
            self.assertIn(key, cfn["Parameters"])
            spec = cfn["Parameters"][key]
            if "AllowedValues" in spec:
                self.assertIn(val, [str(x) for x in spec["AllowedValues"]])

        # Ensure zero wildcard DynamoDB Resource or Action in IAM roles
        for role_id in ("CollectorLambdaRole", "ApiLambdaRole"):
            stmt = cfn["Resources"][role_id]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"][0]
            self.assertNotIn("dynamodb:*", stmt["Action"])
            self.assertNotIn("*", stmt["Resource"])
            log_stmt = cfn["Resources"][role_id]["Properties"]["Policies"][0]["PolicyDocument"]["Statement"][1]
            self.assertEqual(log_stmt["Action"], ["logs:CreateLogStream", "logs:PutLogEvents"])

        # Verify AQI=0 is preserved as valid numeric 0 (not confused with None)
        zero_rec = validate_station_reading(
            {"station_id": "ST0", "timestamp": "2026-12-19T05:50:00Z", "location": "Chennai", "aqi": 0},
            reference_time=REF_TIME,
        )
        self.assertEqual(zero_rec["aqi"], Decimal("0"))
        self.assertEqual(to_dynamodb_attribute_map(zero_rec)["aqi"], {"N": "0"})

        # Verify detect_duplicate_keys trims whitespace
        self.assertEqual(
            detect_duplicate_keys(
                [
                    {"station_id": "ST001 ", "timestamp": "2026-12-19T05:00:00Z"},
                    {"station_id": "ST001", "timestamp": "2026-12-19T05:00:00Z"},
                ],
                "station_id",
                "timestamp",
            ),
            [("ST001", "2026-12-19T05:00:00Z")],
        )

        # Ensure log redaction scrubs sensitive values
        cleaned = redact_log_record(
            {
                "event": "collector_write",
                "api_key": "super-secret",
                "AWS_SECRET_ACCESS_KEY": "do-not-log",
                "headers": {"Authorization": "Bearer xyz"},
                "station_id": "ST001",
            }
        )
        self.assertEqual(cleaned["api_key"], "[REDACTED]")
        self.assertEqual(cleaned["AWS_SECRET_ACCESS_KEY"], "[REDACTED]")
        self.assertEqual(cleaned["headers"]["Authorization"], "[REDACTED]")
        self.assertEqual(cleaned["station_id"], "ST001")


if __name__ == "__main__":
    unittest.main()
