"""Integration tests against Member 3's actual backend code on origin/recommendation-engine.

Covers scenarios 13 (/stations) and 14 (/recommendations) end-to-end without
modifying or duplicating Member 3's files on this branch.
Loads backend/ read-only into a temporary directory via `git archive`.

NOTE: Uses FakeDynamoResource locally — does NOT hit live AWS DynamoDB.
"""

from __future__ import annotations

from datetime import datetime, timezone
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

from infrastructure.dynamodb.validators import (
    validate_forecast_record,
    validate_station_reading,
)
from tests.database.fake_dynamodb import FakeDynamoResource, FakeDynamoTable

REPO_ROOT = Path(__file__).resolve().parents[2]
REF_TIME = datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc)
API_ROLE_ACTIONS = {"dynamodb:Scan", "dynamodb:Query"}


def _load_member3_backend() -> tuple[tempfile.TemporaryDirectory[str], dict]:
    """Extract Member 3's backend package from origin/recommendation-engine into temp dir."""
    tmpdir = tempfile.TemporaryDirectory(prefix="m3_backend_")
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", "origin/recommendation-engine", "backend"],
        check=True,
        capture_output=True,
    )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tf:
        tf.extractall(path=tmpdir.name, filter="data")

    backend_dir = str(Path(tmpdir.name) / "backend")
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)

    from src.config import Settings
    from src.lambda_handler import handle_request
    from src.repository import DynamoDBRepository

    return tmpdir, {
        "Settings": Settings,
        "handle_request": handle_request,
        "DynamoDBRepository": DynamoDBRepository,
        "backend_dir": backend_dir,
    }


class TestMember3Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir, cls._m3 = _load_member3_backend()

    @classmethod
    def tearDownClass(cls) -> None:
        backend_dir = cls._m3["backend_dir"]
        if backend_dir in sys.path:
            sys.path.remove(backend_dir)
        cls._tmpdir.cleanup()

    def _settings(self):
        return self._m3["Settings"](
            aws_region="ap-southeast-2",
            readings_table="AirQualityReadings",
            forecasts_table="AirQualityForecasts",
            data_backend="dynamodb",
            fresh_max_minutes=30,
            delayed_max_minutes=120,
            recommendation_min_hours=6,
            recommendation_max_hours=12,
            forecast_stale_hours=6,
            local_host="localhost",
            local_port=8000,
            cors_allow_origin="*",
        )

    def _build_tables(
        self,
        *,
        readings_allowed=API_ROLE_ACTIONS,
        forecasts_allowed=API_ROLE_ACTIONS,
        readings_unavailable=False,
        forecasts_unavailable=False,
    ):
        readings = FakeDynamoTable(
            "AirQualityReadings",
            "station_id",
            "timestamp",
            allowed_actions=readings_allowed,
            unavailable=readings_unavailable,
            page_size=2,
        )
        forecasts = FakeDynamoTable(
            "AirQualityForecasts",
            "location_id",
            "forecast_time",
            allowed_actions=forecasts_allowed,
            unavailable=forecasts_unavailable,
            page_size=3,
        )
        resource = FakeDynamoResource(
            {"AirQualityReadings": readings, "AirQualityForecasts": forecasts}
        )
        repo = self._m3["DynamoDBRepository"](
            region_name="ap-southeast-2",
            readings_table_name="AirQualityReadings",
            forecasts_table_name="AirQualityForecasts",
            dynamodb_resource=resource,
        )
        return readings, forecasts, repo

    # Scenario 13a: /stations with empty table never fabricates readings
    def test_13_stations_empty_table_returns_404(self) -> None:
        _, _, repo = self._build_tables()
        resp = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/stations", "queryStringParameters": {"location": "Chennai"}},
            repository=repo,
            settings=self._settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp["statusCode"], 404)
        body = json.loads(resp["body"])
        self.assertFalse(body["success"])
        self.assertEqual(body["error"]["code"], "DATA_NOT_AVAILABLE")

    # Scenario 13b: /stations integrates with validated DynamoDB readings & preserves nulls
    def test_13_stations_integration_with_history_and_nulls(self) -> None:
        readings, _, repo = self._build_tables()
        records = [
            # Older reading for ST001 (must NOT be returned as latest)
            {
                "station_id": "ST001",
                "timestamp": "2026-12-19T04:00:00Z",
                "station_name": "Chennai Central Station",
                "location": "Chennai",
                "lat": 13.0827,
                "lon": 80.2707,
                "aqi": 180,
                "pm25": 80.0,
                "pm10": 120.0,
            },
            # Newer reading for ST001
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
            # Null AQI reading (must remain null, never 0)
            {
                "station_id": "ST003",
                "timestamp": "2026-12-19T05:45:00Z",
                "station_name": "Guindy Ground Station",
                "location": "Chennai",
                "lat": 13.0067,
                "lon": 80.2206,
                "aqi": None,
                "pm25": None,
                "pm10": 64.0,
            },
        ]
        # Seed using Collector role permissions (PutItem/BatchWriteItem), then switch to API role (Scan/Query)
        readings.allowed_actions = {"dynamodb:PutItem", "dynamodb:BatchWriteItem"}
        for rec in records:
            readings.put_item(Item=validate_station_reading(rec, reference_time=REF_TIME))
        readings.allowed_actions = API_ROLE_ACTIONS

        resp = self._m3["handle_request"](
            {
                "httpMethod": "GET",
                "path": "/stations",
                "queryStringParameters": {"location": "Chennai", "lat": "13.0827", "lon": "80.2707"},
            },
            repository=repo,
            settings=self._settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self.assertTrue(body["success"])
        self.assertEqual(body["location"], "Chennai")
        self.assertEqual(len(body["stations"]), 2)

        by_id = {s["station_id"]: s for s in body["stations"]}
        for st in body["stations"]:
            self.assertEqual(
                set(st.keys()),
                {"station_id", "station_name", "aqi", "distance_km", "freshness", "timestamp"},
            )
        self.assertEqual(by_id["ST001"]["aqi"], 112)
        self.assertEqual(by_id["ST001"]["timestamp"], "2026-12-19T05:50:00Z")
        self.assertEqual(by_id["ST001"]["freshness"], "Fresh")
        self.assertEqual(by_id["ST001"]["distance_km"], 0.0)
        self.assertIsNone(by_id["ST003"]["aqi"])
        # Confirm pagination ran across multiple pages
        self.assertGreaterEqual(readings.scan_count, 2)

    # Scenario 13c: /stations handles IAM AccessDeniedException and DynamoDB outage safely
    def test_13_stations_handles_iam_denied_and_outage(self) -> None:
        _, _, denied_repo = self._build_tables(readings_allowed=set())
        resp_denied = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/stations", "queryStringParameters": {"location": "Chennai"}},
            repository=denied_repo,
            settings=self._settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp_denied["statusCode"], 500)
        self.assertEqual(json.loads(resp_denied["body"])["error"]["code"], "INTERNAL_ERROR")

        _, _, down_repo = self._build_tables(readings_unavailable=True)
        resp_down = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/stations", "queryStringParameters": {"location": "Chennai"}},
            repository=down_repo,
            settings=self._settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp_down["statusCode"], 500)
        self.assertEqual(json.loads(resp_down["body"])["error"]["code"], "INTERNAL_ERROR")

    # Scenario 14a: /recommendations with empty table never fabricates forecast
    def test_14_recommendations_empty_table_returns_404(self) -> None:
        _, _, repo = self._build_tables()
        resp = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": {"location": "Ground A"}},
            repository=repo,
            settings=self._settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp["statusCode"], 404)
        body = json.loads(resp["body"])
        self.assertFalse(body["success"])
        self.assertEqual(body["error"]["code"], "FORECAST_UNAVAILABLE")

    # Scenario 14b: /recommendations exact Query + case-insensitive Scan fallback
    def test_14_recommendations_integration_query_and_nulls(self) -> None:
        _, forecasts, repo = self._build_tables()
        hourly = [
            ("2026-12-19T06:00:00Z", 150),
            ("2026-12-19T07:00:00Z", 132),
            ("2026-12-19T08:00:00Z", None),  # missing predicted_aqi must be skipped safely
            ("2026-12-19T09:00:00Z", 104),  # best slot
            ("2026-12-19T10:00:00Z", 128),
            ("2026-12-19T11:00:00Z", 156),
        ]
        # Seed using Collector role permissions (PutItem/BatchWriteItem), then switch to API role (Scan/Query)
        forecasts.allowed_actions = {"dynamodb:PutItem", "dynamodb:BatchWriteItem"}
        for ftime, aqi in hourly:
            forecasts.put_item(
                Item=validate_forecast_record(
                    {
                        "location_id": "Ground A",
                        "forecast_time": ftime,
                        "predicted_aqi": aqi,
                        "pm25": None if aqi is None else 45.0,
                        "pm10": None if aqi is None else 75.0,
                        "updated_at": "2026-12-19T05:50:00Z",
                    },
                    reference_time=REF_TIME,
                )
            )
        forecasts.allowed_actions = API_ROLE_ACTIONS

        # Exact match uses Query (zero Scans!)
        resp_exact = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": {"location": "Ground A"}},
            repository=repo,
            settings=self._settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp_exact["statusCode"], 200)
        body = json.loads(resp_exact["body"])
        self.assertEqual(
            set(body.keys()),
            {
                "success",
                "location",
                "recommended_window",
                "forecast_aqi",
                "assessment",
                "reason",
                "forecast_updated_at",
            },
        )
        self.assertTrue(body["success"])
        self.assertEqual(body["recommended_window"], {"start": "09:00", "end": "10:00"})
        self.assertEqual(body["forecast_aqi"], 104)
        self.assertEqual(body["forecast_updated_at"], "2026-12-19T05:50:00Z")
        self.assertGreaterEqual(forecasts.query_count, 2)
        self.assertEqual(forecasts.scan_count, 0)

        # Lowercase query exercises Member 3's Scan fallback (proves Scan IAM permission is required)
        resp_case = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": {"location": "ground a"}},
            repository=repo,
            settings=self._settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp_case["statusCode"], 200)
        self.assertGreaterEqual(forecasts.scan_count, 1)

    # Scenario 14c: /recommendations with IAM denied / DynamoDB outage
    def test_14_recommendations_handles_iam_denied_and_outage(self) -> None:
        _, _, denied_repo = self._build_tables(forecasts_allowed=set())
        resp_denied = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": {"location": "Ground A"}},
            repository=denied_repo,
            settings=self._settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp_denied["statusCode"], 500)
        self.assertEqual(json.loads(resp_denied["body"])["error"]["code"], "INTERNAL_ERROR")

        _, _, down_repo = self._build_tables(forecasts_unavailable=True)
        resp_down = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": {"location": "Ground A"}},
            repository=down_repo,
            settings=self._settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp_down["statusCode"], 500)
        self.assertEqual(json.loads(resp_down["body"])["error"]["code"], "INTERNAL_ERROR")


if __name__ == "__main__":
    unittest.main()
