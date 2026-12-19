from datetime import datetime, timezone
import json
import unittest

from src.lambda_handler import handle_request
from src.repository import MockFixturesRepository


class TestLambdaHandler(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 18, 9, 10, 0, tzinfo=timezone.utc)
        self.repo = MockFixturesRepository(reference_time=self.now)

    def test_get_stations_contract_format(self) -> None:
        event = {
            "httpMethod": "GET",
            "path": "/stations",
            "queryStringParameters": {
                "lat": "13.0827",
                "lon": "80.2707",
                "location": "Chennai",
            },
        }
        res = handle_request(event, repository=self.repo, reference_time=self.now)
        self.assertEqual(res["statusCode"], 200)
        self.assertEqual(res["headers"]["Access-Control-Allow-Origin"], "*")

        body = json.loads(res["body"])
        self.assertTrue(body["success"])
        self.assertEqual(body["location"], "Chennai")
        self.assertIsInstance(body["stations"], list)
        self.assertGreaterEqual(len(body["stations"]), 1)

        expected_keys = {
            "station_id",
            "station_name",
            "aqi",
            "distance_km",
            "freshness",
            "timestamp",
        }
        for station in body["stations"]:
            self.assertEqual(set(station.keys()), expected_keys)

        # Verify ST003 preserves null AQI instead of 0
        st3 = next(s for s in body["stations"] if s["station_id"] == "ST003")
        self.assertIsNone(st3["aqi"])

    def test_get_stations_invalid_coordinates_returns_400(self) -> None:
        event = {
            "httpMethod": "GET",
            "path": "/stations",
            "queryStringParameters": {"lat": "999", "lon": "80.27"},
        }
        res = handle_request(event, repository=self.repo, reference_time=self.now)
        self.assertEqual(res["statusCode"], 400)
        body = json.loads(res["body"])
        self.assertFalse(body["success"])
        self.assertEqual(body["error"]["code"], "INVALID_LOCATION")

    def test_get_stations_missing_data_returns_404(self) -> None:
        empty_repo = MockFixturesRepository(stations=[], forecasts=[], reference_time=self.now)
        event = {
            "httpMethod": "GET",
            "path": "/stations",
            "queryStringParameters": {"lat": "13.0827", "lon": "80.2707"},
        }
        res = handle_request(event, repository=empty_repo, reference_time=self.now)
        self.assertEqual(res["statusCode"], 404)
        body = json.loads(res["body"])
        self.assertFalse(body["success"])
        self.assertEqual(body["error"]["code"], "DATA_NOT_AVAILABLE")

    def test_get_recommendations_contract_format_apigw_v2(self) -> None:
        event = {
            "requestContext": {"http": {"method": "GET"}},
            "rawPath": "/prod/recommendations",
            "queryStringParameters": {"location": "Ground A"},
        }
        res = handle_request(event, repository=self.repo, reference_time=self.now)
        self.assertEqual(res["statusCode"], 200)
        body = json.loads(res["body"])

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
        self.assertEqual(body["location"], "Ground A")
        self.assertEqual(set(body["recommended_window"].keys()), {"start", "end"})
        self.assertEqual(body["forecast_aqi"], 110)

    def test_get_recommendations_missing_location_returns_400(self) -> None:
        event = {
            "httpMethod": "GET",
            "path": "/recommendations",
            "queryStringParameters": {},
        }
        res = handle_request(event, repository=self.repo, reference_time=self.now)
        self.assertEqual(res["statusCode"], 400)
        body = json.loads(res["body"])
        self.assertFalse(body["success"])
        self.assertEqual(body["error"]["code"], "INVALID_LOCATION")

    def test_get_recommendations_unavailable_returns_404(self) -> None:
        event = {
            "httpMethod": "GET",
            "path": "/recommendations",
            "queryStringParameters": {"location": "Unknown Place"},
        }
        res = handle_request(event, repository=self.repo, reference_time=self.now)
        self.assertEqual(res["statusCode"], 404)
        body = json.loads(res["body"])
        self.assertFalse(body["success"])
        self.assertEqual(body["error"]["code"], "FORECAST_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
