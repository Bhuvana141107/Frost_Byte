from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import unittest

from src.analyzer import format_utc_timestamp
from src.config import Settings
from src.lambda_handler import build_repository, handle_request
from src.recommender import ForecastUnavailableError, recommend_clear_air_window
from src.repository import DynamoDBRepository, MockFixturesRepository


class _PaginatedFakeTable:
    def __init__(self, scan_pages=None, query_pages=None, fail=False) -> None:
        self._scan_pages = scan_pages or [{"Items": []}]
        self._query_pages = query_pages or [{"Items": []}]
        self._fail = fail
        self._scan_idx = 0
        self._query_idx = 0

    def scan(self, **kwargs):
        if self._fail:
            raise RuntimeError("DynamoDB scan error")
        page = self._scan_pages[self._scan_idx]
        self._scan_idx += 1
        return page

    def query(self, **kwargs):
        if self._fail:
            raise RuntimeError("DynamoDB query error")
        page = self._query_pages[self._query_idx]
        self._query_idx += 1
        return page


class _FakeDynamoResource:
    def __init__(self, readings_table, forecasts_table) -> None:
        self._tables = {
            "AirQualityReadings": readings_table,
            "AirQualityForecasts": forecasts_table,
        }

    def Table(self, name: str):
        return self._tables[name]


class TestIntegrationReadiness(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 18, 11, 15, 0, tzinfo=timezone.utc)
        self.dynamodb_settings = Settings(
            aws_region="ap-south-1",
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

    def test_repositories_return_identical_internal_schema_and_utc_z_timestamps(self) -> None:
        mock_repo = MockFixturesRepository(reference_time=self.now)
        mock_stations = mock_repo.get_stations_with_latest_readings(location="Chennai")
        mock_forecasts = mock_repo.get_forecasts_for_location("Chennai")

        readings_table = _PaginatedFakeTable(
            scan_pages=[
                {
                    "Items": [
                        {
                            "station_id": "ST001",
                            "station_name": "Station A",
                            "location": "Chennai",
                            "lat": Decimal("13.0827"),
                            "lon": Decimal("80.2707"),
                            "aqi": Decimal("112"),
                            "pm25": Decimal("45.0"),
                            "pm10": Decimal("78.0"),
                            # +05:30 timestamp should normalize to UTC Z
                            "timestamp": "2026-12-18T16:35:00+05:30",
                        }
                    ]
                }
            ]
        )
        forecasts_table = _PaginatedFakeTable(
            query_pages=[
                {
                    "Items": [
                        {
                            "location_id": "Chennai",
                            "forecast_time": "2026-12-18T17:30:00+05:30",
                            "predicted_aqi": Decimal("104"),
                            "pm25": Decimal("39.0"),
                            "pm10": Decimal("68.0"),
                            "updated_at": "2026-12-18T16:30:00+05:30",
                        }
                    ]
                }
            ]
        )
        ddb_repo = DynamoDBRepository(
            region_name="ap-south-1",
            readings_table_name="AirQualityReadings",
            forecasts_table_name="AirQualityForecasts",
            dynamodb_resource=_FakeDynamoResource(readings_table, forecasts_table),
        )

        ddb_stations = ddb_repo.get_stations_with_latest_readings(location="Chennai")
        ddb_forecasts = ddb_repo.get_forecasts_for_location("Chennai")

        self.assertEqual(set(mock_stations[0].keys()), set(ddb_stations[0].keys()))
        self.assertEqual(set(mock_forecasts[0].keys()), set(ddb_forecasts[0].keys()))
        self.assertEqual(ddb_stations[0]["timestamp"], "2026-12-18T11:05:00Z")
        self.assertEqual(ddb_forecasts[0]["forecast_time"], "2026-12-18T12:00:00Z")
        self.assertEqual(ddb_forecasts[0]["updated_at"], "2026-12-18T11:00:00Z")
        self.assertIsInstance(ddb_stations[0]["aqi"], int)
        self.assertIsInstance(ddb_stations[0]["lat"], float)

    def test_get_stations_handles_missing_coords_missing_aqi_and_mixed_ages(self) -> None:
        readings_table = _PaginatedFakeTable(
            scan_pages=[
                {
                    "Items": [
                        {
                            "station_id": "ST_NO_COORDS",
                            "station_name": "No Coords Station",
                            "location": "Chennai",
                            "lat": None,
                            "lon": None,
                            "aqi": Decimal("95"),
                            "timestamp": "2026-12-18T11:05:00Z",  # 10 min -> Fresh
                        },
                        {
                            "station_id": "ST_NO_AQI",
                            "station_name": "No AQI Station",
                            "location": "Chennai",
                            "lat": Decimal("13.0827"),
                            "lon": Decimal("80.2707"),
                            "aqi": None,
                            "timestamp": "2026-12-18T11:00:00Z",  # 15 min -> Fresh
                        },
                        {
                            "station_id": "ST_OLD",
                            "station_name": "Old Station",
                            "location": "Chennai",
                            "lat": Decimal("13.0827"),
                            "lon": Decimal("80.2707"),
                            "aqi": Decimal("80"),
                            "timestamp": "2026-12-18T06:00:00Z",  # 315 min -> Stale
                        },
                        {
                            "station_id": "ST_DELAYED",
                            "station_name": "Delayed Station",
                            "location": "Chennai",
                            "lat": Decimal("13.0500"),
                            "lon": Decimal("80.2500"),
                            "aqi": Decimal("120"),
                            "timestamp": "2026-12-18T10:15:00Z",  # 60 min -> Delayed
                        },
                    ]
                }
            ]
        )
        ddb_repo = DynamoDBRepository(
            "ap-south-1",
            "AirQualityReadings",
            "AirQualityForecasts",
            dynamodb_resource=_FakeDynamoResource(readings_table, _PaginatedFakeTable()),
        )

        event = {
            "httpMethod": "GET",
            "path": "/stations",
            "queryStringParameters": {"lat": "13.0827", "lon": "80.2707", "location": "Chennai"},
        }
        res = handle_request(
            event,
            repository=ddb_repo,
            settings=self.dynamodb_settings,
            reference_time=self.now,
        )
        self.assertEqual(res["statusCode"], 200)
        body = json.loads(res["body"])
        stations = body["stations"]
        self.assertEqual(
            [s["station_id"] for s in stations],
            ["ST_DELAYED", "ST_NO_COORDS", "ST_NO_AQI", "ST_OLD"],
        )

        no_coords = next(s for s in stations if s["station_id"] == "ST_NO_COORDS")
        self.assertIsNone(no_coords["distance_km"])
        no_aqi = next(s for s in stations if s["station_id"] == "ST_NO_AQI")
        self.assertIsNone(no_aqi["aqi"])

    def test_get_recommendations_handles_gaps_null_aqi_and_pagination(self) -> None:
        base_hour = self.now.replace(minute=0, second=0, microsecond=0)
        upd = "2026-12-18T11:00:00Z"
        forecasts_table = _PaginatedFakeTable(
            query_pages=[
                {
                    "Items": [
                        {
                            "location_id": "Chennai",
                            "forecast_time": format_utc_timestamp(base_hour + timedelta(hours=1)),
                            "predicted_aqi": Decimal("150"),
                            "updated_at": upd,
                        },
                        {
                            "location_id": "Chennai",
                            "forecast_time": format_utc_timestamp(base_hour + timedelta(hours=2)),
                            "predicted_aqi": None,  # missing forecast AQI for +2h
                            "updated_at": upd,
                        },
                    ],
                    "LastEvaluatedKey": {"location_id": "Chennai", "forecast_time": "p1"},
                },
                {
                    "Items": [
                        {
                            "location_id": "Chennai",
                            "forecast_time": format_utc_timestamp(base_hour + timedelta(hours=4)),
                            "predicted_aqi": Decimal("104"),
                            "updated_at": upd,
                        },
                        {
                            "location_id": "Chennai",
                            "forecast_time": format_utc_timestamp(base_hour + timedelta(hours=6)),
                            "predicted_aqi": Decimal("165"),
                            "updated_at": upd,
                        },
                    ]
                },
            ]
        )
        ddb_repo = DynamoDBRepository(
            "ap-south-1",
            "AirQualityReadings",
            "AirQualityForecasts",
            dynamodb_resource=_FakeDynamoResource(_PaginatedFakeTable(), forecasts_table),
        )

        # 1h window selects lowest valid forecast (+4h = 15:00-16:00 UTC)
        res_1h = handle_request(
            {
                "httpMethod": "GET",
                "path": "/recommendations",
                "queryStringParameters": {"location": "Chennai"},
            },
            repository=ddb_repo,
            settings=self.dynamodb_settings,
            reference_time=self.now,
        )
        self.assertEqual(res_1h["statusCode"], 200)
        body_1h = json.loads(res_1h["body"])
        self.assertEqual(body_1h["forecast_aqi"], 104)
        self.assertEqual(body_1h["recommended_window"], {"start": "15:00", "end": "16:00"})
        self.assertEqual(body_1h["forecast_updated_at"], upd)

    def test_get_recommendations_no_continuous_window_returns_404(self) -> None:
        base_hour = self.now.replace(minute=0, second=0, microsecond=0)
        upd = "2026-12-18T11:00:00Z"
        # Valid hours are non-consecutive (+1h, +3h, +5h), so no 2-hour continuous window exists
        forecasts_table = _PaginatedFakeTable(
            query_pages=[
                {
                    "Items": [
                        {
                            "location_id": "Chennai",
                            "forecast_time": format_utc_timestamp(base_hour + timedelta(hours=1)),
                            "predicted_aqi": Decimal("110"),
                            "updated_at": upd,
                        },
                        {
                            "location_id": "Chennai",
                            "forecast_time": format_utc_timestamp(base_hour + timedelta(hours=3)),
                            "predicted_aqi": Decimal("120"),
                            "updated_at": upd,
                        },
                        {
                            "location_id": "Chennai",
                            "forecast_time": format_utc_timestamp(base_hour + timedelta(hours=5)),
                            "predicted_aqi": Decimal("130"),
                            "updated_at": upd,
                        },
                    ]
                }
            ]
        )
        ddb_repo = DynamoDBRepository(
            "ap-south-1",
            "AirQualityReadings",
            "AirQualityForecasts",
            dynamodb_resource=_FakeDynamoResource(_PaginatedFakeTable(), forecasts_table),
        )
        res = handle_request(
            {
                "httpMethod": "GET",
                "path": "/recommendations",
                "queryStringParameters": {"location": "Chennai", "window_hours": "2"},
            },
            repository=ddb_repo,
            settings=self.dynamodb_settings,
            reference_time=self.now,
        )
        self.assertEqual(res["statusCode"], 404)
        body = json.loads(res["body"])
        self.assertEqual(body["error"]["code"], "FORECAST_UNAVAILABLE")

    def test_recommender_never_substitutes_observed_aqi_for_forecasts(self) -> None:
        observed_readings = [
            {
                "station_id": "ST001",
                "location": "Chennai",
                "aqi": 95,
                "timestamp": "2026-12-18T11:05:00Z",
            },
            {
                "station_id": "ST002",
                "location": "Chennai",
                "aqi": 110,
                "timestamp": "2026-12-18T11:00:00Z",
            },
        ]
        with self.assertRaises(ForecastUnavailableError):
            recommend_clear_air_window(observed_readings, reference_time=self.now)

    def test_dynamodb_mode_never_falls_back_to_mock_data_when_empty_or_failing(self) -> None:
        repo_instance = build_repository(self.dynamodb_settings)
        self.assertIsInstance(repo_instance, DynamoDBRepository)

        empty_ddb = DynamoDBRepository(
            "ap-south-1",
            "AirQualityReadings",
            "AirQualityForecasts",
            dynamodb_resource=_FakeDynamoResource(
                _PaginatedFakeTable(scan_pages=[{"Items": []}]),
                _PaginatedFakeTable(query_pages=[{"Items": []}], scan_pages=[{"Items": []}]),
            ),
        )
        stations_res = handle_request(
            {
                "httpMethod": "GET",
                "path": "/stations",
                "queryStringParameters": {"lat": "13.0827", "lon": "80.2707", "location": "Chennai"},
            },
            repository=empty_ddb,
            settings=self.dynamodb_settings,
            reference_time=self.now,
        )
        self.assertEqual(stations_res["statusCode"], 404)
        self.assertEqual(json.loads(stations_res["body"])["error"]["code"], "DATA_NOT_AVAILABLE")

        recs_res = handle_request(
            {
                "httpMethod": "GET",
                "path": "/recommendations",
                "queryStringParameters": {"location": "Ground A"},
            },
            repository=empty_ddb,
            settings=self.dynamodb_settings,
            reference_time=self.now,
        )
        self.assertEqual(recs_res["statusCode"], 404)
        self.assertEqual(json.loads(recs_res["body"])["error"]["code"], "FORECAST_UNAVAILABLE")

        failing_ddb = DynamoDBRepository(
            "ap-south-1",
            "AirQualityReadings",
            "AirQualityForecasts",
            dynamodb_resource=_FakeDynamoResource(
                _PaginatedFakeTable(fail=True),
                _PaginatedFakeTable(fail=True),
            ),
        )
        err_res = handle_request(
            {
                "httpMethod": "GET",
                "path": "/stations",
                "queryStringParameters": {"lat": "13.0827", "lon": "80.2707"},
            },
            repository=failing_ddb,
            settings=self.dynamodb_settings,
            reference_time=self.now,
        )
        self.assertEqual(err_res["statusCode"], 500)
        self.assertEqual(json.loads(err_res["body"])["error"]["code"], "INTERNAL_ERROR")


if __name__ == "__main__":
    unittest.main()
