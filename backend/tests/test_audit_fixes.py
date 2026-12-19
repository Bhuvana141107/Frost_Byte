from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import unittest

from src.analyzer import classify_freshness, compare_stations, format_utc_timestamp
from src.config import Settings
from src.lambda_handler import _DYNAMODB_REPO_CACHE, build_repository, handle_request
from src.local_server import LocalAPIGatewayHandler
from src.recommender import ForecastUnavailableError, recommend_clear_air_window
from src.repository import MockFixturesRepository


def _make_settings(
    data_backend: str = "mock",
    recommendation_min_hours: int = 6,
    recommendation_max_hours: int = 12,
) -> Settings:
    return Settings(
        aws_region="ap-south-1",
        readings_table="AirQualityReadings",
        forecasts_table="AirQualityForecasts",
        data_backend=data_backend,
        fresh_max_minutes=30,
        delayed_max_minutes=120,
        recommendation_min_hours=recommendation_min_hours,
        recommendation_max_hours=recommendation_max_hours,
        forecast_stale_hours=6,
        local_host="localhost",
        local_port=8000,
        cors_allow_origin="*",
    )


class TestStationComparisonFixes(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone.utc)

    def test_freshness_exact_boundaries(self) -> None:
        self.assertEqual(classify_freshness("2026-12-18T09:30:00Z", reference_time=self.now), "Fresh")
        self.assertEqual(classify_freshness("2026-12-18T09:29:00Z", reference_time=self.now), "Delayed")
        self.assertEqual(classify_freshness("2026-12-18T08:00:00Z", reference_time=self.now), "Delayed")
        self.assertEqual(classify_freshness("2026-12-18T07:59:00Z", reference_time=self.now), "Stale")
        # Clock-skew tolerance: 3 min ahead -> Fresh; 6 min ahead -> Unknown
        self.assertEqual(classify_freshness("2026-12-18T10:03:00Z", reference_time=self.now), "Fresh")
        self.assertEqual(classify_freshness("2026-12-18T10:06:00Z", reference_time=self.now), "Unknown")

    def test_radius_filtering_excludes_far_and_unknown_distance_stations(self) -> None:
        repo = MockFixturesRepository(
            stations=[
                {
                    "station_id": "ST_NEAR",
                    "station_name": "Near Station",
                    "location": "Chennai",
                    "lat": 13.0827,
                    "lon": 80.2707,
                    "aqi": 110,
                    "timestamp": "2026-12-18T09:50:00Z",
                },
                {
                    "station_id": "ST_FAR",
                    "station_name": "Far Station",
                    "location": "Chennai",
                    "lat": 13.2500,
                    "lon": 80.3500,
                    "aqi": 90,
                    "timestamp": "2026-12-18T09:55:00Z",
                },
                {
                    "station_id": "ST_NO_COORDS",
                    "station_name": "Missing Coords",
                    "location": "Chennai",
                    "lat": None,
                    "lon": None,
                    "aqi": 85,
                    "timestamp": "2026-12-18T09:55:00Z",
                },
            ],
            reference_time=self.now,
        )
        res = handle_request(
            {
                "httpMethod": "GET",
                "path": "/stations",
                "queryStringParameters": {
                    "lat": "13.0827",
                    "lon": "80.2707",
                    "location": "Chennai",
                    "max_radius_km": "5",
                },
            },
            repository=repo,
            reference_time=self.now,
        )
        self.assertEqual(res["statusCode"], 200)
        stations = json.loads(res["body"])["stations"]
        self.assertEqual([s["station_id"] for s in stations], ["ST_NEAR"])

    def test_location_filtering_applied_even_when_coordinates_provided(self) -> None:
        repo = MockFixturesRepository(
            stations=[
                {
                    "station_id": "ST_CHN",
                    "station_name": "Chennai Station",
                    "location": "Chennai",
                    "lat": 13.0827,
                    "lon": 80.2707,
                    "aqi": 112,
                    "timestamp": "2026-12-18T09:50:00Z",
                },
                {
                    "station_id": "ST_BLR",
                    "station_name": "Bengaluru Station",
                    "location": "Bengaluru",
                    "lat": 12.9716,
                    "lon": 77.5946,
                    "aqi": 70,
                    "timestamp": "2026-12-18T09:55:00Z",
                },
            ],
            reference_time=self.now,
        )
        res = handle_request(
            {
                "httpMethod": "GET",
                "path": "/stations",
                "queryStringParameters": {
                    "lat": "13.0827",
                    "lon": "80.2707",
                    "location": "Chennai",
                },
            },
            repository=repo,
            reference_time=self.now,
        )
        self.assertEqual(res["statusCode"], 200)
        stations = json.loads(res["body"])["stations"]
        self.assertEqual([s["station_id"] for s in stations], ["ST_CHN"])

    def test_distant_fresh_station_does_not_outrank_nearby_delayed_station(self) -> None:
        stations = compare_stations(
            station_readings=[
                {
                    "station_id": "ST_DISTANT_FRESH",
                    "station_name": "Distant Fresh",
                    "lat": 13.6000,
                    "lon": 80.2707,  # ~57.5 km away
                    "aqi": 95,
                    "timestamp": "2026-12-18T09:55:00Z",  # Fresh (5 min)
                },
                {
                    "station_id": "ST_NEAR_DELAYED",
                    "station_name": "Near Delayed",
                    "lat": 13.0900,
                    "lon": 80.2707,  # ~0.81 km away
                    "aqi": 120,
                    "timestamp": "2026-12-18T09:10:00Z",  # Delayed (50 min)
                },
                {
                    "station_id": "ST_NEAR_STALE",
                    "station_name": "Near Stale",
                    "lat": 13.0827,
                    "lon": 80.2707,  # 0.0 km away
                    "aqi": 60,
                    "timestamp": "2026-12-18T06:00:00Z",  # Stale (240 min)
                },
            ],
            user_lat=13.0827,
            user_lon=80.2707,
            reference_time=self.now,
        )
        self.assertEqual(
            [s["station_id"] for s in stations],
            ["ST_NEAR_DELAYED", "ST_DISTANT_FRESH", "ST_NEAR_STALE"],
        )
        self.assertEqual(stations[0]["freshness"], "Delayed")
        self.assertEqual(stations[1]["freshness"], "Fresh")
        self.assertEqual(stations[2]["freshness"], "Stale")

    def test_partial_and_invalid_coordinates_and_radius_errors(self) -> None:
        repo = MockFixturesRepository(reference_time=self.now)
        bad_queries = [
            {"lat": "13.0827"},
            {"lon": "80.2707"},
            {"lat": "NaN", "lon": "80.2707"},
            {"lat": "13.0827", "lon": "inf"},
            {"lat": "13.0827", "lon": "80.2707", "max_radius_km": "0"},
            {"lat": "13.0827", "lon": "80.2707", "max_radius_km": "-3"},
            {"lat": "13.0827", "lon": "80.2707", "max_radius_km": "abc"},
        ]
        for qs in bad_queries:
            with self.subTest(qs=qs):
                res = handle_request(
                    {"httpMethod": "GET", "path": "/stations", "queryStringParameters": qs},
                    repository=repo,
                    reference_time=self.now,
                )
                self.assertEqual(res["statusCode"], 400)
                self.assertEqual(json.loads(res["body"])["error"]["code"], "INVALID_LOCATION")


class TestRecommendationEngineFixes(unittest.TestCase):
    def test_almost_completed_current_hour_is_excluded(self) -> None:
        now = datetime(2026, 12, 18, 11, 45, 0, tzinfo=timezone.utc)
        upd = "2026-12-18T11:30:00Z"
        forecasts = [
            # 11:00 has lowest AQI, but only 15 min remain in 11:00-12:00
            {"location_id": "Ground A", "forecast_time": "2026-12-18T11:00:00Z", "predicted_aqi": 70, "updated_at": upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T12:00:00Z", "predicted_aqi": 105, "updated_at": upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T13:00:00Z", "predicted_aqi": 140, "updated_at": upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T14:00:00Z", "predicted_aqi": 150, "updated_at": upd},
        ]
        result = recommend_clear_air_window(forecasts, reference_time=now)
        self.assertEqual(result.start, "12:00")
        self.assertEqual(result.end, "13:00")
        self.assertEqual(result.forecast_aqi, 105)

    def test_horizon_does_not_exceed_max_hours(self) -> None:
        now = datetime(2026, 12, 18, 10, 10, 0, tzinfo=timezone.utc)
        upd = "2026-12-18T10:00:00Z"
        forecasts = [
            {"location_id": "Ground A", "forecast_time": "2026-12-18T11:00:00Z", "predicted_aqi": 130, "updated_at": upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T12:00:00Z", "predicted_aqi": 115, "updated_at": upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T13:00:00Z", "predicted_aqi": 145, "updated_at": upd},
            # +12h slot (22:00-23:00) would end at +13h beyond horizon_hours=12 -> must be excluded
            {"location_id": "Ground A", "forecast_time": "2026-12-18T22:00:00Z", "predicted_aqi": 60, "updated_at": upd},
        ]
        result = recommend_clear_air_window(forecasts, reference_time=now, horizon_hours=12)
        self.assertEqual(result.start, "12:00")
        self.assertEqual(result.forecast_aqi, 115)

    def test_newer_null_prediction_replaces_older_prediction_during_deduplication(self) -> None:
        now = datetime(2026, 12, 18, 10, 10, 0, tzinfo=timezone.utc)
        forecasts = [
            # Older forecast predicted 65 for 11:00, newer update explicitly cleared it to None
            {"location_id": "Ground A", "forecast_time": "2026-12-18T11:00:00Z", "predicted_aqi": 65, "updated_at": "2026-12-18T09:00:00Z"},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T11:00:00Z", "predicted_aqi": None, "updated_at": "2026-12-18T10:00:00Z"},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T12:00:00Z", "predicted_aqi": 115, "updated_at": "2026-12-18T10:00:00Z"},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T13:00:00Z", "predicted_aqi": 135, "updated_at": "2026-12-18T10:00:00Z"},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T14:00:00Z", "predicted_aqi": 150, "updated_at": "2026-12-18T10:00:00Z"},
        ]
        result = recommend_clear_air_window(forecasts, reference_time=now)
        self.assertEqual(result.start, "12:00")
        self.assertEqual(result.forecast_aqi, 115)

    def test_future_updated_at_is_rejected(self) -> None:
        now = datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone.utc)
        future_upd = "2026-12-18T12:00:00Z"
        forecasts = [
            {"location_id": "Ground A", "forecast_time": "2026-12-18T11:00:00Z", "predicted_aqi": 110, "updated_at": future_upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T12:00:00Z", "predicted_aqi": 120, "updated_at": future_upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T13:00:00Z", "predicted_aqi": 130, "updated_at": future_upd},
        ]
        with self.assertRaises(ForecastUnavailableError):
            recommend_clear_air_window(forecasts, reference_time=now)

    def test_one_fresh_point_does_not_mask_stale_records(self) -> None:
        now = datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone.utc)
        stale_upd = "2026-12-18T01:00:00Z"  # 9 hours old
        fresh_upd = "2026-12-18T09:50:00Z"
        forecasts = [
            {"location_id": "Ground A", "forecast_time": "2026-12-18T11:00:00Z", "predicted_aqi": 100, "updated_at": stale_upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T12:00:00Z", "predicted_aqi": 110, "updated_at": stale_upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T13:00:00Z", "predicted_aqi": 120, "updated_at": stale_upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T14:00:00Z", "predicted_aqi": 130, "updated_at": fresh_upd},
        ]
        with self.assertRaises(ForecastUnavailableError):
            recommend_clear_air_window(forecasts, reference_time=now)

    def test_recommendation_min_hours_setting_enforced(self) -> None:
        now = datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone.utc)
        upd = "2026-12-18T09:50:00Z"
        base = now.replace(minute=0, second=0, microsecond=0)
        forecasts = [
            {
                "location_id": "Ground A",
                "forecast_time": format_utc_timestamp(base + timedelta(hours=h)),
                "predicted_aqi": 110 + h * 10,
                "updated_at": upd,
            }
            for h in range(1, 5)  # 4 valid hours
        ]
        repo = MockFixturesRepository(forecasts=forecasts, reference_time=now)
        # With RECOMMENDATION_MIN_HOURS=10 -> requires max(3, 10 // 2)=5 valid hours -> 404
        res = handle_request(
            {
                "httpMethod": "GET",
                "path": "/recommendations",
                "queryStringParameters": {"location": "Ground A"},
            },
            repository=repo,
            settings=_make_settings(recommendation_min_hours=10),
            reference_time=now,
        )
        self.assertEqual(res["statusCode"], 404)
        self.assertEqual(json.loads(res["body"])["error"]["code"], "FORECAST_UNAVAILABLE")


class TestAPIAndLambdaFixes(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 18, 10, 10, 0, tzinfo=timezone.utc)
        self.repo = MockFixturesRepository(reference_time=self.now)

    def test_unsupported_http_methods_return_405_json(self) -> None:
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            with self.subTest(method=method):
                res = handle_request(
                    {"httpMethod": method, "path": "/stations"},
                    repository=self.repo,
                    reference_time=self.now,
                )
                self.assertEqual(res["statusCode"], 405)
                self.assertEqual(res["headers"]["Allow"], "GET,OPTIONS")
                body = json.loads(res["body"])
                self.assertFalse(body["success"])
                self.assertEqual(body["error"]["code"], "METHOD_NOT_ALLOWED")

    def test_invalid_api_paths_return_404_not_found(self) -> None:
        for bad_path in ("/unknown", "/foo/stations", "/api/v1/recommendations", "/stations/extra"):
            with self.subTest(path=bad_path):
                res = handle_request(
                    {"httpMethod": "GET", "path": bad_path},
                    repository=self.repo,
                    reference_time=self.now,
                )
                self.assertEqual(res["statusCode"], 404)
                body = json.loads(res["body"])
                self.assertFalse(body["success"])
                self.assertEqual(body["error"]["code"], "NOT_FOUND")

    def test_options_preflight_returns_200_with_cors_headers(self) -> None:
        res = handle_request(
            {"httpMethod": "OPTIONS", "path": "/stations"},
            repository=self.repo,
            reference_time=self.now,
        )
        self.assertEqual(res["statusCode"], 200)
        self.assertEqual(res["headers"]["Access-Control-Allow-Origin"], "*")
        self.assertIn("GET", res["headers"]["Access-Control-Allow-Methods"])
        self.assertTrue(json.loads(res["body"])["success"])

    def test_multivalue_query_string_parameters_supported(self) -> None:
        res = handle_request(
            {
                "httpMethod": "GET",
                "path": "/stations",
                "multiValueQueryStringParameters": {
                    "lat": ["13.0827"],
                    "lon": ["80.2707"],
                    "location": ["Chennai"],
                },
            },
            repository=self.repo,
            reference_time=self.now,
        )
        self.assertEqual(res["statusCode"], 200)
        self.assertEqual(json.loads(res["body"])["location"], "Chennai")

    def test_warm_lambda_reuses_dynamodb_repository_instance(self) -> None:
        _DYNAMODB_REPO_CACHE.clear()
        cfg = _make_settings(data_backend="dynamodb")
        first = build_repository(cfg)
        second = build_repository(cfg)
        self.assertIs(first, second)

    def test_local_server_returns_json_on_unsupported_method(self) -> None:
        handler = LocalAPIGatewayHandler.__new__(LocalAPIGatewayHandler)
        handler.path = "/stations"
        handler.headers = {}
        handler.wfile = BytesIO()
        status_codes = []
        sent_headers = {}

        handler.send_response = lambda code: status_codes.append(code)
        handler.send_header = lambda k, v: sent_headers.__setitem__(k, v)
        handler.end_headers = lambda: None

        handler.do_POST()
        self.assertEqual(status_codes, [405])
        self.assertEqual(sent_headers.get("Content-Type"), "application/json")
        payload = json.loads(handler.wfile.getvalue().decode("utf-8"))
        self.assertFalse(payload["success"])
        self.assertEqual(payload["error"]["code"], "METHOD_NOT_ALLOWED")


if __name__ == "__main__":
    unittest.main()
