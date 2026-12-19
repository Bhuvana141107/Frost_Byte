"""Real 4-member cross-branch integration tests (Members 1, 2, 3, and 4).

Reads unmodified code directly from GitHub branches in this repo:
- Member 1: origin/frontend (canonical location IDs + response field shapes)
- Member 2: origin/data-collection (validation + exact collector record schemas)
- Member 3: origin/recommendation-engine (actual lambda_handler + DynamoDBRepository)
- Member 4: database-integration (validators, DynamoDBWriter, adapters, unified_gateway)

NOTE: 100% local offline tests — does NOT modify other branches or touch live AWS.
"""

from __future__ import annotations

from datetime import datetime, timezone
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import unittest

from infrastructure.dynamodb.client import DynamoDBWriter
from infrastructure.dynamodb.validators import (
    from_dynamodb_attribute_map,
    validate_forecast_record as m4_validate_forecast,
    validate_station_reading as m4_validate_reading,
)
from infrastructure.integration.api_read_adapter import ApiReadAdapter
from infrastructure.integration.collector_adapter import CollectorStorageAdapter
from infrastructure.integration.unified_gateway import (
    air_quality_record_to_frontend,
    forecasts_to_frontend_recommendations,
    stations_contract_to_frontend,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
REF_TIME = datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc)


def _extract_branch_dir(branch: str, subdir: str) -> tempfile.TemporaryDirectory[str]:
    tmpdir = tempfile.TemporaryDirectory(prefix=f"frost_{branch.split('/')[-1]}_")
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", branch, subdir],
        check=True,
        capture_output=True,
    )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tf:
        tf.extractall(path=tmpdir.name, filter="data")
    return tmpdir


class _InMemoryDualStore:
    def __init__(self) -> None:
        self.tables: dict[str, dict[tuple[str, str], dict]] = {
            "AirQualityReadings": {},
            "AirQualityForecasts": {},
        }

    def put_item(self, **kwargs):
        t = kwargs["TableName"]
        item = kwargs["Item"]
        key = (
            (item["station_id"]["S"], item["timestamp"]["S"])
            if t == "AirQualityReadings"
            else (item["location_id"]["S"], item["forecast_time"]["S"])
        )
        self.tables[t][key] = item
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def batch_write_item(self, **kwargs):
        for t, reqs in kwargs["RequestItems"].items():
            for req in reqs:
                self.put_item(TableName=t, Item=req["PutRequest"]["Item"])
        return {"UnprocessedItems": {}}

    def Table(self, name: str):
        return _DualTableView(self, name)


class _DualTableView:
    def __init__(self, store: _InMemoryDualStore, name: str) -> None:
        self._store = store
        self._name = name

    def _rows(self):
        return [
            (k, from_dynamodb_attribute_map(v))
            for k, v in sorted(self._store.tables[self._name].items())
        ]

    def scan(self, **kwargs):
        return {"Items": [doc for _, doc in self._rows()]}

    def query(self, **kwargs):
        ke = kwargs["KeyConditionExpression"]
        pk = ke["Eq"] if isinstance(ke, dict) else ke.get_expression()["values"][1]
        return {"Items": [doc for (p, _), doc in self._rows() if p == str(pk)]}


class TestFull4MemberIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._m2_tmp = _extract_branch_dir("origin/data-collection", "clear_air_window")
        cls._m3_tmp = _extract_branch_dir("origin/recommendation-engine", "backend")

        m2_root = str(Path(cls._m2_tmp.name) / "clear_air_window")
        m3_root = str(Path(cls._m3_tmp.name) / "backend")
        cls._m2_root = m2_root
        cls._m3_root = m3_root

        sys.path.insert(0, m2_root)
        from data_collector.validation import (
            validate_forecast_record as m2_validate_forecast,
            validate_observation_record as m2_validate_observation,
        )
        cls._m2_validate_obs = staticmethod(m2_validate_observation)
        cls._m2_validate_fc = staticmethod(m2_validate_forecast)

        sys.path.insert(0, m3_root)
        from src.config import Settings
        from src.lambda_handler import handle_request
        cls._m3_settings = Settings(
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
        cls._m3_handle = staticmethod(handle_request)

    @classmethod
    def tearDownClass(cls) -> None:
        for p in (cls._m2_root, cls._m3_root):
            if p in sys.path:
                sys.path.remove(p)
        cls._m2_tmp.cleanup()
        cls._m3_tmp.cleanup()

    def test_member1_and_member2_canonical_location_ids_match(self) -> None:
        m1_demo = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "show", "origin/frontend:src/data/demoStations.ts"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        m1_loc_ids = set(re.findall(r"locationId:\s*'(loc-[a-z]+)'", m1_demo))

        m2_locs_json = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "show", "origin/data-collection:clear_air_window/config/locations.json"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        m2_locs = json.loads(m2_locs_json)["locations"]
        m2_loc_ids = {entry["location_id"] for entry in m2_locs}

        self.assertEqual(m1_loc_ids, m2_loc_ids)
        self.assertEqual(len(m2_loc_ids), 5)

        # Document current real-data readiness: Member 2 safely keeps configured=false until verified
        for entry in m2_locs:
            self.assertFalse(entry["configured"])
            self.assertIsNone(entry["openaq_location_id"])

    def test_member2_schema_compatible_with_member4_and_member3_null_behavior(self) -> None:
        # Exact shape produced by Member 2 OpenAQ collector (aqi=None)
        m2_obs = {
            "station_id": "st-nr-01",
            "timestamp": "2026-12-19T05:50:00Z",
            "location": "loc-northridge",
            "station_name": "Northridge Valley",
            "lat": 47.6205,
            "lon": -122.3493,
            "aqi": None,
            "pm25": 32.4,
            "pm10": 54.1,
        }
        # Exact shape produced by Member 2 Open-Meteo collector (predicted_aqi=None)
        m2_fc = [
            {
                "location_id": "loc-northridge",
                "forecast_time": f"2026-12-19T{h:02d}:00:00Z",
                "updated_at": "2026-12-19T05:50:00Z",
                "predicted_aqi": None,
                "pm25": 20.0 + h,
                "pm10": 35.0 + h,
            }
            for h in range(6, 12)
        ]

        # Must pass BOTH Member 2's AND Member 4's validators
        self.assertTrue(self._m2_validate_obs(m2_obs))
        m4_validate_reading(m2_obs, reference_time=REF_TIME)
        for fc in m2_fc:
            self.assertTrue(self._m2_validate_fc(fc))
            m4_validate_forecast(fc, reference_time=REF_TIME)

        store = _InMemoryDualStore()
        collector = CollectorStorageAdapter(
            DynamoDBWriter("ap-southeast-2", dynamodb_client=store)
        )
        reader = ApiReadAdapter("ap-southeast-2", dynamodb_resource=store)
        collector.save_observation(m2_obs, reference_time=REF_TIME)
        collector.save_hourly_forecasts(m2_fc, reference_time=REF_TIME)

        # Member 3 GET /stations succeeds and preserves aqi=None
        st_resp = self._m3_handle(
            {"httpMethod": "GET", "path": "/stations", "queryStringParameters": {"location": "loc-northridge"}},
            repository=reader,
            settings=self._m3_settings,
            reference_time=REF_TIME,
        )
        self.assertEqual(st_resp["statusCode"], 200)
        st_body = json.loads(st_resp["body"])
        self.assertIsNone(st_body["stations"][0]["aqi"])

        # Translate to Member 1 frontend shapes (stations + air-quality + hourly forecast)
        raw_stations = reader.get_stations_with_latest_readings(location="loc-northridge")
        fe_stations = stations_contract_to_frontend(st_body, raw_stations)
        self.assertEqual(fe_stations["stations"][0]["stationId"], "st-nr-01")
        self.assertEqual(fe_stations["stations"][0]["locationId"], "loc-northridge")
        self.assertEqual(fe_stations["stations"][0]["freshness"], "recent")
        self.assertIsNone(fe_stations["stations"][0]["aqi"])
        self.assertEqual(fe_stations["stations"][0]["pm25"], 32.4)

        fe_aq = air_quality_record_to_frontend(
            raw_stations, location_id="loc-northridge", reference_time=REF_TIME
        )
        self.assertIsNotNone(fe_aq["observation"])
        self.assertIsNone(fe_aq["observation"]["aqi"])
        self.assertEqual(fe_aq["observation"]["pm25"], 32.4)

        # Critical real-team finding: because Member 2 leaves predicted_aqi=None,
        # Member 3's GET /recommendations returns 404 FORECAST_UNAVAILABLE.
        rec_resp = self._m3_handle(
            {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": {"location": "loc-northridge"}},
            repository=reader,
            settings=self._m3_settings,
            reference_time=REF_TIME,
        )
        self.assertEqual(rec_resp["statusCode"], 404)
        self.assertEqual(json.loads(rec_resp["body"])["error"]["code"], "FORECAST_UNAVAILABLE")

        # Unified gateway still surfaces the real PM2.5/PM10 hourly forecast to Member 1
        raw_fc = reader.get_forecasts_for_location("loc-northridge")
        fe_rec = forecasts_to_frontend_recommendations(
            "loc-northridge", raw_fc, contract_recommendation=None, location_name="Northridge Valley"
        )
        self.assertEqual(len(fe_rec["hourlyForecast"]), 6)
        self.assertIsNone(fe_rec["hourlyForecast"][0]["aqi"])
        self.assertEqual(fe_rec["hourlyForecast"][0]["pm25"], 26.0)
        self.assertNotIn("recommendation", fe_rec)

    def test_full_flow_with_numeric_aqi_and_frontend_translation(self) -> None:
        store = _InMemoryDualStore()
        collector = CollectorStorageAdapter(
            DynamoDBWriter("ap-southeast-2", dynamodb_client=store)
        )
        reader = ApiReadAdapter("ap-southeast-2", dynamodb_resource=store)
        forecasts = [
            {
                "location_id": "loc-harborfront",
                "forecast_time": f"2026-12-19T{h:02d}:00:00Z",
                "updated_at": "2026-12-19T05:50:00Z",
                "predicted_aqi": aqi,
                "pm25": 20.0,
                "pm10": 40.0,
            }
            for h, aqi in [(6, 130), (7, 118), (8, 92), (9, 108), (10, 125), (11, 145)]
        ]
        collector.save_hourly_forecasts(forecasts, reference_time=REF_TIME)

        rec_resp = self._m3_handle(
            {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": {"location": "loc-harborfront"}},
            repository=reader,
            settings=self._m3_settings,
            reference_time=REF_TIME,
        )
        self.assertEqual(rec_resp["statusCode"], 200)
        rec_body = json.loads(rec_resp["body"])
        fe_rec = forecasts_to_frontend_recommendations(
            "loc-harborfront",
            reader.get_forecasts_for_location("loc-harborfront"),
            contract_recommendation=rec_body,
            location_name="Harborfront District",
        )
        self.assertTrue(fe_rec["recommendation"]["hasSufficientData"])
        self.assertEqual(fe_rec["recommendation"]["primaryWindow"]["startTime"], "08:00")
        self.assertEqual(fe_rec["recommendation"]["primaryWindow"]["expectedAqi"], 92)
        self.assertFalse(fe_rec["recommendation"]["isDemoData"])


if __name__ == "__main__":
    unittest.main()
