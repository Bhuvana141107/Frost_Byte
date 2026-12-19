import os
import unittest
from unittest.mock import MagicMock, patch

from tests._dependency_stubs import ensure_dependency_stubs

ensure_dependency_stubs()

from data_collector import lambda_function  # noqa: E402


class TestLambdaHandler(unittest.TestCase):
    def test_default_unconfigured_locations_run_without_aws_or_api_calls(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(lambda_function, "_create_writer") as mock_writer_factory,
            patch.object(lambda_function, "collect_station_observation") as mock_obs,
            patch.object(lambda_function, "collect_hourly_forecast") as mock_fc,
        ):
            result = lambda_function.lambda_handler({}, None)

        self.assertTrue(result["success"])
        self.assertEqual(result["region"], "ap-southeast-2")
        self.assertEqual(result["readings_table"], "AirQualityReadings")
        self.assertEqual(result["forecasts_table"], "AirQualityForecasts")
        self.assertEqual(result["observations_written"], 0)
        self.assertEqual(result["forecasts_written"], 0)
        self.assertEqual(len(result["unconfigured_observations"]), 5)
        self.assertEqual(len(result["unconfigured_forecasts"]), 5)
        mock_writer_factory.assert_not_called()
        mock_obs.assert_not_called()
        mock_fc.assert_not_called()

    def test_partial_failure_does_not_stop_other_locations(self):
        locations = [
            {
                "location_id": "loc-northridge",
                "station_id": "st-nr-01",
                "location_name": "Northridge Valley",
                "station_name": "Northridge Valley",
                "lat": 28.61,
                "lon": 77.21,
                "openaq_location_id": 1001,
                "configured": True,
            },
            {
                "location_id": "loc-harborfront",
                "station_id": "st-hf-01",
                "location_name": "Harborfront District",
                "station_name": "Harborfront District",
                "lat": 19.07,
                "lon": 72.87,
                "openaq_location_id": 1002,
                "configured": True,
            },
            {
                "location_id": "loc-pinecrest",
                "station_id": "st-pb-01",
                "location_name": "Pinecrest Basin",
                "station_name": "Pinecrest Basin",
                "lat": None,
                "lon": None,
                "openaq_location_id": None,
                "configured": False,
            },
        ]

        mock_writer = MagicMock()
        mock_writer.put_observation.return_value = True
        mock_writer.put_forecasts.return_value = 2

        sample_obs = {
            "station_id": "st-hf-01",
            "timestamp": "2026-12-19T10:00:00Z",
            "location": "loc-harborfront",
            "station_name": "Harborfront District",
            "lat": 19.07,
            "lon": 72.87,
            "aqi": None,
            "pm25": 24.0,
            "pm10": 51.0,
        }
        sample_fc = [
            {
                "location_id": "loc-northridge",
                "forecast_time": "2026-12-19T12:00:00Z",
                "updated_at": "2026-12-19T10:00:00Z",
                "predicted_aqi": None,
                "pm25": 20.0,
                "pm10": 40.0,
            },
            {
                "location_id": "loc-northridge",
                "forecast_time": "2026-12-19T13:00:00Z",
                "updated_at": "2026-12-19T10:00:00Z",
                "predicted_aqi": None,
                "pm25": 22.0,
                "pm10": 42.0,
            },
        ]

        with (
            patch.dict(os.environ, {"AWS_REGION": "ap-southeast-2"}, clear=True),
            patch.object(lambda_function, "load_locations", return_value=locations),
            patch.object(lambda_function, "_create_writer", return_value=mock_writer),
            patch.object(
                lambda_function,
                "collect_station_observation",
                side_effect=[RuntimeError("OpenAQ timeout"), sample_obs],
            ),
            patch.object(
                lambda_function,
                "collect_hourly_forecast",
                return_value=sample_fc,
            ) as mock_fc,
        ):
            result = lambda_function.lambda_handler({"forecast_hours": 6}, None)

        self.assertFalse(result["success"])
        self.assertEqual(result["observations_written"], 1)
        self.assertEqual(result["forecasts_written"], 4)
        self.assertEqual(result["unconfigured_observations"], ["st-pb-01"])
        self.assertEqual(result["unconfigured_forecasts"], ["loc-pinecrest"])
        self.assertEqual(len(result["failures"]), 1)
        self.assertEqual(result["failures"][0]["station_id"], "st-nr-01")
        self.assertEqual(result["failures"][0]["kind"], "observation")
        self.assertEqual(mock_fc.call_args.kwargs["forecast_hours"], 6)

    def test_duplicate_observation_counted_as_skipped(self):
        locations = [{
            "location_id": "loc-northridge",
            "station_id": "st-nr-01",
            "location_name": "Northridge Valley",
            "station_name": "Northridge Valley",
            "lat": 28.61,
            "lon": 77.21,
            "openaq_location_id": 1001,
            "configured": True,
        }]
        mock_writer = MagicMock()
        mock_writer.put_observation.return_value = False
        mock_writer.put_forecasts.return_value = 0

        with (
            patch.object(lambda_function, "load_locations", return_value=locations),
            patch.object(lambda_function, "_create_writer", return_value=mock_writer),
            patch.object(lambda_function, "collect_station_observation", return_value={"station_id": "st-nr-01"}),
            patch.object(lambda_function, "collect_hourly_forecast", return_value=[]),
        ):
            result = lambda_function.lambda_handler({}, None)

        self.assertTrue(result["success"])
        self.assertEqual(result["observations_written"], 0)
        self.assertEqual(result["observations_skipped_duplicates"], 1)

    def test_missing_locations_file_returns_structured_failure(self):
        with patch.object(lambda_function, "load_locations", side_effect=FileNotFoundError("missing")):
            result = lambda_function.lambda_handler({}, None)

        self.assertFalse(result["success"])
        self.assertEqual(result["failures"][0]["kind"], "locations")


if __name__ == "__main__":
    unittest.main()
