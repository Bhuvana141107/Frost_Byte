"""Phase 4 local integration-readiness flow tests (Member 4).

Connects a shared in-memory DynamoDB store across BOTH interfaces:
- Write side (Member 2 boundary): CollectorStorageAdapter -> DynamoDBWriter -> low-level put_item/batch_write_item (Collector IAM role)
- Read side (Member 3 boundary): ApiReadAdapter AND unmodified Member 3 lambda_handler (origin/recommendation-engine) -> Table scan/query (API IAM role)

NOTE: 100% local offline simulation — does NOT authenticate to or touch live AWS.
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

from infrastructure.cloudwatch.logger import StructuredJsonLogger
from infrastructure.dynamodb.client import (
    DynamoDBWriter,
    PermissionDeniedError,
    SchemaValidationError,
    ServiceUnavailableError,
)
from infrastructure.dynamodb.validators import from_dynamodb_attribute_map
from infrastructure.integration.api_read_adapter import (
    ApiReadAdapter,
    build_api_read_adapter_from_env,
)
from infrastructure.integration.collector_adapter import (
    CollectorStorageAdapter,
    build_collector_adapter_from_env,
)
from infrastructure.integration.contracts import (
    API_CONTRACT_ERROR_CODES,
    API_CONTRACT_FORECASTS_TABLE,
    API_CONTRACT_READINGS_TABLE,
    FORECASTS_EXPECTED_FIELDS,
    FORECASTS_PRIMARY_KEY,
    READINGS_EXPECTED_FIELDS,
    READINGS_PRIMARY_KEY,
    RECOMMENDATIONS_RESPONSE_FIELDS,
    STATIONS_ITEM_RESPONSE_FIELDS,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
REF_TIME = datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc)
COLLECTOR_ACTIONS = {"dynamodb:PutItem", "dynamodb:BatchWriteItem"}
API_ACTIONS = {"dynamodb:Scan", "dynamodb:Query"}


class _SharedDynamoStore:
    """Shared typed AttributeValue store exposing both low-level Client and Table Resource views."""

    def __init__(self) -> None:
        self.schemas = {
            API_CONTRACT_READINGS_TABLE: READINGS_PRIMARY_KEY,
            API_CONTRACT_FORECASTS_TABLE: FORECASTS_PRIMARY_KEY,
        }
        self.tables: dict[str, dict[tuple[str, str], dict]] = {
            name: {} for name in self.schemas
        }
        self.unavailable = False

    def client_view(self, *, allowed_actions=COLLECTOR_ACTIONS):
        return _SharedClientView(self, allowed_actions)

    def resource_view(self, *, allowed_actions=API_ACTIONS):
        return _SharedResourceView(self, allowed_actions)


class _SharedClientView:
    def __init__(self, store: _SharedDynamoStore, allowed_actions: set[str]) -> None:
        self._store = store
        self._allowed = allowed_actions

    def _guard(self, table_name: str, action: str) -> None:
        if self._store.unavailable:
            raise RuntimeError(f"EndpointConnectionError: unable to reach {table_name}")
        if action not in self._allowed:
            raise RuntimeError(f"AccessDeniedException: denied {action} on {table_name}")

    def _key(self, table_name: str, item: dict) -> tuple[str, str]:
        pk, sk = self._store.schemas[table_name]
        return (item[pk]["S"], item[sk]["S"])

    def put_item(self, **kwargs):
        table_name = kwargs["TableName"]
        self._guard(table_name, "dynamodb:PutItem")
        item = kwargs["Item"]
        key = self._key(table_name, item)
        cond = kwargs.get("ConditionExpression") or ""
        if "attribute_not_exists" in cond and key in self._store.tables[table_name]:
            raise RuntimeError("ConditionalCheckFailedException: item exists")
        self._store.tables[table_name][key] = item
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def batch_write_item(self, **kwargs):
        for table_name, reqs in kwargs["RequestItems"].items():
            self._guard(table_name, "dynamodb:BatchWriteItem")
            for req in reqs:
                item = req["PutRequest"]["Item"]
                self._store.tables[table_name][self._key(table_name, item)] = item
        return {"UnprocessedItems": {}}

    def scan(self, **kwargs):
        self._guard(kwargs["TableName"], "dynamodb:Scan")
        return {"Items": []}


class _SharedTableView:
    def __init__(self, store: _SharedDynamoStore, name: str, allowed_actions: set[str]) -> None:
        self._store = store
        self.name = name
        self._allowed = allowed_actions
        self.scan_count = 0
        self.query_count = 0

    def _guard(self, action: str) -> None:
        if self._store.unavailable:
            raise RuntimeError(f"EndpointConnectionError: unable to reach {self.name}")
        if action not in self._allowed:
            raise RuntimeError(f"AccessDeniedException: denied {action} on {self.name}")

    def _decoded(self) -> list[tuple[tuple[str, str], dict]]:
        return [
            (k, from_dynamodb_attribute_map(v))
            for k, v in sorted(self._store.tables[self.name].items())
        ]

    def scan(self, **kwargs):
        self._guard("dynamodb:Scan")
        self.scan_count += 1
        return {"Items": [doc for _, doc in self._decoded()]}

    def query(self, **kwargs):
        self._guard("dynamodb:Query")
        self.query_count += 1
        key_expr = kwargs.get("KeyConditionExpression")
        pk_val = key_expr["Eq"] if isinstance(key_expr, dict) else key_expr.get_expression()["values"][1]
        return {"Items": [doc for (pk, _), doc in self._decoded() if pk == str(pk_val)]}

    def put_item(self, **kwargs):
        self._guard("dynamodb:PutItem")


class _SharedResourceView:
    def __init__(self, store: _SharedDynamoStore, allowed_actions: set[str]) -> None:
        self._store = store
        self._allowed = allowed_actions
        self.tables = {
            name: _SharedTableView(store, name, allowed_actions)
            for name in store.schemas
        }

    def Table(self, name: str) -> _SharedTableView:
        return self.tables[name]


def _load_member3_backend():
    tmpdir = tempfile.TemporaryDirectory(prefix="m3_phase4_")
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
    return tmpdir, {"Settings": Settings, "handle_request": handle_request, "backend_dir": backend_dir}


class TestPhase4IntegrationFlows(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir, cls._m3 = _load_member3_backend()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._m3["backend_dir"] in sys.path:
            sys.path.remove(cls._m3["backend_dir"])
        cls._tmpdir.cleanup()

    def _m3_settings(self):
        return self._m3["Settings"](
            aws_region="ap-southeast-2",
            readings_table=API_CONTRACT_READINGS_TABLE,
            forecasts_table=API_CONTRACT_FORECASTS_TABLE,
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

    def _build_pair(self, store: _SharedDynamoStore):
        c_buf, a_buf = io.StringIO(), io.StringIO()
        c_logger = StructuredJsonLogger("clear-air-window-collector", stream=c_buf)
        a_logger = StructuredJsonLogger("clear-air-window-api", stream=a_buf)
        writer = DynamoDBWriter(
            "ap-southeast-2",
            dynamodb_client=store.client_view(allowed_actions=COLLECTOR_ACTIONS),
            logger=c_logger,
        )
        collector = CollectorStorageAdapter(writer=writer, logger=c_logger)
        resource = store.resource_view(allowed_actions=API_ACTIONS)
        api_adapter = ApiReadAdapter(
            "ap-southeast-2",
            dynamodb_resource=resource,
            logger=a_logger,
        )
        return collector, api_adapter, resource, c_buf, a_buf

    def test_e2e_collector_to_stations_api_flow(self) -> None:
        store = _SharedDynamoStore()
        collector, api_adapter, _, c_buf, a_buf = self._build_pair(store)

        summary = collector.save_observations_batch(
            [
                # Older duplicate of ST001 (should be superseded)
                {
                    "station_id": "ST001",
                    "timestamp": "2026-12-19T04:00:00Z",
                    "station_name": "Station A",
                    "location": "Chennai",
                    "lat": 13.0827,
                    "lon": 80.2707,
                    "aqi": 170,
                    "pm25": 70.0,
                    "pm10": 110.0,
                },
                # Latest ST001 (Fresh)
                {
                    "station_id": "ST001",
                    "timestamp": "2026-12-19T05:50:00Z",
                    "station_name": "Station A",
                    "location": "Chennai",
                    "lat": 13.0827,
                    "lon": 80.2707,
                    "aqi": 112,
                    "pm25": 45.0,
                    "pm10": 78.0,
                },
                # Null AQI ST003 (must remain None, never 0)
                {
                    "station_id": "ST003",
                    "timestamp": "2026-12-19T05:45:00Z",
                    "station_name": "Station C",
                    "location": "Chennai",
                    "lat": 13.0067,
                    "lon": 80.2206,
                    "aqi": None,
                    "pm25": None,
                    "pm10": 64.0,
                },
                # Valid zero AQI ST005 (must remain 0, never None)
                {
                    "station_id": "ST005",
                    "timestamp": "2026-12-19T05:55:00Z",
                    "station_name": "Station E",
                    "location": "Chennai",
                    "lat": 13.0900,
                    "lon": 80.2800,
                    "aqi": 0,
                    "pm25": 0.0,
                    "pm10": 10.0,
                },
            ],
            reference_time=REF_TIME,
            request_id="col-req-1",
        )
        self.assertEqual(summary["written_count"], 4)

        resp = self._m3["handle_request"](
            {
                "httpMethod": "GET",
                "path": "/stations",
                "queryStringParameters": {"location": "Chennai", "lat": "13.0827", "lon": "80.2707"},
            },
            repository=api_adapter,
            settings=self._m3_settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self.assertTrue(body["success"])
        self.assertEqual(len(body["stations"]), 3)
        by_id = {s["station_id"]: s for s in body["stations"]}
        for st in body["stations"]:
            self.assertEqual(set(st.keys()), STATIONS_ITEM_RESPONSE_FIELDS)
        self.assertEqual(by_id["ST001"]["aqi"], 112)
        self.assertIsNone(by_id["ST003"]["aqi"])
        self.assertEqual(by_id["ST005"]["aqi"], 0)
        self.assertEqual(by_id["ST001"]["freshness"], "Fresh")

        # Verify structured JSON logs emitted on both sides
        c_log = json.loads(c_buf.getvalue().strip().splitlines()[-1])
        a_log = json.loads(a_buf.getvalue().strip().splitlines()[-1])
        for req_key in ("timestamp", "level", "service", "request_id", "event", "status"):
            self.assertIn(req_key, c_log)
            self.assertIn(req_key, a_log)
        self.assertEqual(c_log["request_id"], "col-req-1")
        self.assertEqual(a_log["query_mode"], "scan")
        self.assertEqual(a_log["record_count"], 3)

    def test_e2e_collector_to_recommendations_api_flow(self) -> None:
        store = _SharedDynamoStore()
        collector, api_adapter, resource, _, a_buf = self._build_pair(store)

        hourly = [
            ("2026-12-19T06:00:00Z", 150),
            ("2026-12-19T07:00:00Z", 132),
            ("2026-12-19T08:00:00Z", None),
            ("2026-12-19T09:00:00Z", 104),
            ("2026-12-19T10:00:00Z", 128),
            ("2026-12-19T11:00:00Z", 156),
        ]
        summary = collector.save_hourly_forecasts(
            [
                {
                    "location_id": "Ground A",
                    "forecast_time": ftime,
                    "predicted_aqi": aqi,
                    "pm25": None if aqi is None else 44.0,
                    "pm10": None if aqi is None else 72.0,
                    "updated_at": "2026-12-19T05:50:00Z",
                }
                for ftime, aqi in hourly
            ],
            reference_time=REF_TIME,
            request_id="col-fc-1",
        )
        self.assertEqual(summary["written_count"], 6)

        # Exact PK Query (zero scans)
        resp_exact = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": {"location": "Ground A"}},
            repository=api_adapter,
            settings=self._m3_settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp_exact["statusCode"], 200)
        body = json.loads(resp_exact["body"])
        self.assertEqual(set(body.keys()), RECOMMENDATIONS_RESPONSE_FIELDS)
        self.assertEqual(body["recommended_window"], {"start": "09:00", "end": "10:00"})
        self.assertEqual(body["forecast_aqi"], 104)
        self.assertEqual(resource.Table(API_CONTRACT_FORECASTS_TABLE).query_count, 1)
        self.assertEqual(resource.Table(API_CONTRACT_FORECASTS_TABLE).scan_count, 0)

        # Case-insensitive fallback exercises Scan path
        resp_case = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": {"location": "ground a"}},
            repository=api_adapter,
            settings=self._m3_settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp_case["statusCode"], 200)
        logs = [json.loads(line) for line in a_buf.getvalue().strip().splitlines()]
        self.assertEqual(logs[0]["query_mode"], "query")
        self.assertEqual(logs[1]["query_mode"], "scan_fallback")

    def test_invalid_write_leaves_store_empty_and_triggers_metric_filter_terms(self) -> None:
        store = _SharedDynamoStore()
        collector, api_adapter, _, c_buf, a_buf = self._build_pair(store)

        with self.assertRaises(SchemaValidationError):
            collector.save_observation(
                {"station_id": "ST1", "timestamp": "not-a-timestamp", "location": "Chennai"},
                reference_time=REF_TIME,
                request_id="bad-1",
            )
        # Empty tables must return 404, never fabricated data
        resp_st = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/stations", "queryStringParameters": {"location": "Chennai"}},
            repository=api_adapter,
            settings=self._m3_settings(),
            reference_time=REF_TIME,
        )
        resp_rc = self._m3["handle_request"](
            {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": {"location": "Ground A"}},
            repository=api_adapter,
            settings=self._m3_settings(),
            reference_time=REF_TIME,
        )
        self.assertEqual(resp_st["statusCode"], 404)
        self.assertEqual(resp_rc["statusCode"], 404)
        self.assertEqual(json.loads(resp_st["body"])["error"]["code"], "DATA_NOT_AVAILABLE")
        self.assertEqual(json.loads(resp_rc["body"])["error"]["code"], "FORECAST_UNAVAILABLE")

        # Verify CollectorWriteErrorMetricFilter terms appear in validation error log
        col_err_log = c_buf.getvalue()
        self.assertIn("ERROR", col_err_log)
        self.assertIn("ValidationError", col_err_log)

        # Simulate DynamoDB outage -> verify ApiRepositoryErrorMetricFilter term appears
        store.unavailable = True
        with self.assertRaises(ServiceUnavailableError):
            api_adapter.get_stations_with_latest_readings(location="Chennai", request_id="out-1")
        self.assertIn("Repository failure", a_buf.getvalue())

    def test_cross_role_iam_boundaries_enforced(self) -> None:
        store = _SharedDynamoStore()
        # Writer given API-only permissions -> PutItem must raise PermissionDeniedError
        bad_writer = DynamoDBWriter(
            "ap-southeast-2", dynamodb_client=store.client_view(allowed_actions=API_ACTIONS)
        )
        with self.assertRaises(PermissionDeniedError):
            bad_writer.put_reading(
                {"station_id": "ST1", "timestamp": "2026-12-19T05:50:00Z", "location": "Chennai"},
                reference_time=REF_TIME,
            )
        # ApiReadAdapter given Collector-only permissions -> Scan must raise PermissionDeniedError
        bad_reader = ApiReadAdapter(
            "ap-southeast-2", dynamodb_resource=store.resource_view(allowed_actions=COLLECTOR_ACTIONS)
        )
        with self.assertRaises(PermissionDeniedError):
            bad_reader.get_stations_with_latest_readings(location="Chennai")

    def test_env_builders_and_contract_alignment(self) -> None:
        store = _SharedDynamoStore()
        collector = build_collector_adapter_from_env(dynamodb_client=store.client_view())
        reader = build_api_read_adapter_from_env(dynamodb_resource=store.resource_view())
        self.assertEqual(collector.writer.readings_table_name, API_CONTRACT_READINGS_TABLE)
        self.assertEqual(reader.forecasts_table_name, API_CONTRACT_FORECASTS_TABLE)

        contract_text = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "show", "origin/main:API_CONTRACT.md"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        for token in (
            API_CONTRACT_READINGS_TABLE,
            API_CONTRACT_FORECASTS_TABLE,
            *READINGS_PRIMARY_KEY,
            *FORECASTS_PRIMARY_KEY,
            *FORECASTS_EXPECTED_FIELDS,
            *API_CONTRACT_ERROR_CODES,
        ):
            self.assertIn(token, contract_text)
        # Ensure Member 3 extensions are explicitly separated from base API_CONTRACT Section 7
        self.assertEqual(len(READINGS_EXPECTED_FIELDS), 9)


if __name__ == "__main__":
    unittest.main()
