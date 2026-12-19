import unittest
from unittest.mock import MagicMock, patch

from tests._dependency_stubs import ensure_dependency_stubs

ensure_dependency_stubs()

import requests  # noqa: E402

from data_collector import forecast_collector  # noqa: E402
from data_collector.validation import validate_forecast_record  # noqa: E402

SAMPLE_LOCATION = {
    "location_id": "loc-northridge",
    "station_id": "st-nr-01",
    "location_name": "Northridge Valley",
    "station_name": "Northridge Valley",
    "lat": 28.61,
    "lon": 77.21,
    "openaq_location_id": 2178,
    "configured": True,
}


def _mock_response(payload):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = payload
    resp.raise_for_status.return_value = None
    return resp


class TestForecastCollector(unittest.TestCase):
    def test_successful_forecast_collection_keeps_predicted_aqi_null(self):
        payload = {
            "hourly": {
                "time": ["2026-12-19T12:00", "2026-12-19T13:00Z"],
                "pm2_5": [28.4, 30.1],
                "pm10": [55.2, 58.9],
                # Even if an upstream payload contains us_aqi, it must never map to predicted_aqi.
                "us_aqi": [95, 102],
            }
        }
        with patch.object(forecast_collector.requests, "get", return_value=_mock_response(payload)) as mock_get:
            records = forecast_collector.collect_hourly_forecast(SAMPLE_LOCATION, forecast_hours=12)

        params = mock_get.call_args.kwargs["params"]
        self.assertNotIn("us_aqi", params["hourly"])

        self.assertEqual(len(records), 2)
        for rec in records:
            self.assertTrue(validate_forecast_record(rec))
            self.assertEqual(rec["location_id"], "loc-northridge")
            self.assertIsNone(rec["predicted_aqi"])
            self.assertTrue(rec["forecast_time"].endswith("Z"))
            self.assertTrue(rec["updated_at"].endswith("Z"))
            self.assertNotEqual(rec["forecast_time"], rec["updated_at"])

        self.assertEqual(records[0]["forecast_time"], "2026-12-19T12:00:00Z")
        self.assertEqual(records[0]["pm25"], 28.4)
        self.assertEqual(records[0]["pm10"], 55.2)

    def test_missing_and_invalid_values_handled_gracefully(self):
        payload = {
            "hourly": {
                "time": ["2026-12-19T12:00", "bad-ts", "2026-12-19T14:00"],
                "pm2_5": [15.0, 20.0, -5.0],
                "pm10": [None],
            }
        }
        with patch.object(forecast_collector.requests, "get", return_value=_mock_response(payload)):
            records = forecast_collector.collect_hourly_forecast(SAMPLE_LOCATION)

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["pm25"], 15.0)
        self.assertIsNone(records[0]["pm10"])
        self.assertIsNone(records[1]["pm25"])
        self.assertIsNone(records[1]["pm10"])

    def test_duplicate_forecast_records_deduplicated(self):
        payload = {
            "hourly": {
                "time": ["2026-12-19T12:00", "2026-12-19T12:00:00Z"],
                "pm2_5": [19.0, 19.0],
                "pm10": [None, 44.5],
            }
        }
        with patch.object(forecast_collector.requests, "get", return_value=_mock_response(payload)):
            records = forecast_collector.collect_hourly_forecast(SAMPLE_LOCATION)

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["pm10"], 44.5)

    def test_empty_response_returns_empty_list(self):
        for payload in ({}, {"hourly": {}}, {"hourly": {"time": []}}):
            with self.subTest(payload=payload):
                with patch.object(forecast_collector.requests, "get", return_value=_mock_response(payload)):
                    self.assertEqual(forecast_collector.collect_hourly_forecast(SAMPLE_LOCATION), [])

    def test_timeout_and_bad_response_raise(self):
        with patch.object(
            forecast_collector.requests,
            "get",
            side_effect=requests.exceptions.Timeout("timeout"),
        ):
            with self.assertRaises(requests.exceptions.Timeout):
                forecast_collector.collect_hourly_forecast(SAMPLE_LOCATION)

        with patch.object(
            forecast_collector.requests,
            "get",
            return_value=_mock_response({"hourly": {"time": "not-a-list"}}),
        ):
            with self.assertRaises(ValueError):
                forecast_collector.collect_hourly_forecast(SAMPLE_LOCATION)

    def test_unconfigured_coordinates_skip_api_and_invalid_coords_raise(self):
        missing_coords = dict(SAMPLE_LOCATION, lat=None, lon=None, configured=False)
        with patch.object(forecast_collector.requests, "get") as mock_get:
            self.assertEqual(forecast_collector.collect_hourly_forecast(missing_coords), [])
        mock_get.assert_not_called()

        bad_coords = dict(SAMPLE_LOCATION, lat=120.0, lon=77.0)
        with self.assertRaises(ValueError):
            forecast_collector.collect_hourly_forecast(bad_coords)


if __name__ == "__main__":
    unittest.main()
