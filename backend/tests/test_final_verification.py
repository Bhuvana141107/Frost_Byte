from datetime import datetime, timedelta, timezone
import json
import unittest

from src.analyzer import compare_stations, format_utc_timestamp
from src.lambda_handler import handle_request
from src.recommender import ForecastUnavailableError, recommend_clear_air_window
from src.repository import DynamoDBRepository, MockFixturesRepository


class _MissingAttrFakeTable:
    def __init__(self, scan_items=None, query_items=None) -> None:
        self._scan_items = scan_items or []
        self._query_items = query_items or []

    def scan(self, **kwargs):
        return {"Items": self._scan_items}

    def query(self, **kwargs):
        return {"Items": self._query_items}


class _FakeResource:
    def __init__(self, readings_table, forecasts_table) -> None:
        self._tables = {
            "AirQualityReadings": readings_table,
            "AirQualityForecasts": forecasts_table,
        }

    def Table(self, name: str):
        return self._tables[name]


class TestFinalVerificationCoverage(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 18, 10, 0, 0, tzinfo=timezone.utc)

    def test_unknown_freshness_does_not_outrank_current_stations(self) -> None:
        stations = compare_stations(
            station_readings=[
                {
                    "station_id": "ST_UNKNOWN",
                    "station_name": "Unknown Timestamp Closest",
                    "lat": 13.0827,
                    "lon": 80.2707,  # 0.0 km
                    "aqi": 40,
                    "timestamp": None,
                },
                {
                    "station_id": "ST_DELAYED",
                    "station_name": "Delayed Nearby",
                    "lat": 13.1200,
                    "lon": 80.2707,  # ~4.15 km
                    "aqi": 120,
                    "timestamp": "2026-12-18T09:00:00Z",
                },
            ],
            user_lat=13.0827,
            user_lon=80.2707,
            reference_time=self.now,
        )
        self.assertEqual([s["station_id"] for s in stations], ["ST_DELAYED", "ST_UNKNOWN"])
        self.assertEqual(stations[1]["freshness"], "Unknown")

    def test_missing_updated_at_raises_forecast_unavailable(self) -> None:
        base = self.now.replace(minute=0, second=0, microsecond=0)
        forecasts = [
            {
                "location_id": "Ground A",
                "forecast_time": format_utc_timestamp(base + timedelta(hours=h)),
                "predicted_aqi": 100 + h * 10,
                "updated_at": None,
            }
            for h in range(1, 5)
        ]
        with self.assertRaises(ForecastUnavailableError):
            recommend_clear_air_window(forecasts, reference_time=self.now)

    def test_equal_aqi_windows_tie_breaking_and_similar_assessment(self) -> None:
        upd = "2026-12-18T09:50:00Z"
        # Tie between 11:00 and 13:00 (both AQI 100) -> earliest 11:00-12:00 wins
        tie_forecasts = [
            {"location_id": "Ground A", "forecast_time": "2026-12-18T11:00:00Z", "predicted_aqi": 100, "updated_at": upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T12:00:00Z", "predicted_aqi": 140, "updated_at": upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T13:00:00Z", "predicted_aqi": 100, "updated_at": upd},
            {"location_id": "Ground A", "forecast_time": "2026-12-18T14:00:00Z", "predicted_aqi": 150, "updated_at": upd},
        ]
        tie_res = recommend_clear_air_window(tie_forecasts, reference_time=self.now)
        self.assertEqual(tie_res.start, "11:00")
        self.assertEqual(tie_res.end, "12:00")

        # All hours equal (120) -> earliest window with "Similar across window"
        flat_forecasts = [
            {"location_id": "Ground A", "forecast_time": f"2026-12-18T{11 + i:02d}:00:00Z", "predicted_aqi": 120, "updated_at": upd}
            for i in range(4)
        ]
        flat_res = recommend_clear_air_window(flat_forecasts, reference_time=self.now)
        self.assertEqual(flat_res.start, "11:00")
        self.assertEqual(flat_res.assessment, "Similar across window")

    def test_api_handles_none_query_params_and_invalid_window_hours_without_crashing(self) -> None:
        repo = MockFixturesRepository(reference_time=self.now)

        res_none_qs = handle_request(
            {"httpMethod": "GET", "path": "/stations", "queryStringParameters": None},
            repository=repo,
            reference_time=self.now,
        )
        self.assertEqual(res_none_qs["statusCode"], 400)
        self.assertEqual(json.loads(res_none_qs["body"])["error"]["code"], "INVALID_LOCATION")

        for bad_wh in ("0", "5", "abc"):
            with self.subTest(window_hours=bad_wh):
                res_wh = handle_request(
                    {
                        "httpMethod": "GET",
                        "path": "/recommendations",
                        "queryStringParameters": {"location": "Ground A", "window_hours": bad_wh},
                    },
                    repository=repo,
                    reference_time=self.now,
                )
                self.assertEqual(res_wh["statusCode"], 400)
                self.assertEqual(json.loads(res_wh["body"])["error"]["code"], "INVALID_LOCATION")

    def test_dynamodb_missing_attributes_and_case_insensitive_forecast_fallback(self) -> None:
        readings_table = _MissingAttrFakeTable(
            scan_items=[
                # Minimal item missing station_name, lat, lon, aqi, timestamp
                {"station_id": "ST_MINIMAL", "location": "Chennai"}
            ]
        )
        forecasts_table = _MissingAttrFakeTable(
            query_items=[],
            scan_items=[
                {
                    "location_id": "Ground A",
                    "forecast_time": "2026-12-18T11:00:00Z",
                    "predicted_aqi": 110,
                    "updated_at": "2026-12-18T09:50:00Z",
                }
            ],
        )
        ddb_repo = DynamoDBRepository(
            "ap-south-1",
            "AirQualityReadings",
            "AirQualityForecasts",
            dynamodb_resource=_FakeResource(readings_table, forecasts_table),
        )

        stations = ddb_repo.get_stations_with_latest_readings(location="Chennai")
        self.assertEqual(len(stations), 1)
        analyzed = compare_stations(stations, user_lat=13.0827, user_lon=80.2707, reference_time=self.now)
        self.assertEqual(analyzed[0]["station_id"], "ST_MINIMAL")
        self.assertEqual(analyzed[0]["station_name"], "Chennai")
        self.assertIsNone(analyzed[0]["aqi"])
        self.assertIsNone(analyzed[0]["distance_km"])
        self.assertEqual(analyzed[0]["freshness"], "Unknown")

        forecasts = ddb_repo.get_forecasts_for_location("ground a")
        self.assertEqual(len(forecasts), 1)
        self.assertEqual(forecasts[0]["location_id"], "Ground A")


if __name__ == "__main__":
    unittest.main()
