import json
import os
import tempfile
import unittest
from unittest.mock import patch

from data_collector.config import (
    CANONICAL_LOCATIONS,
    is_forecast_configured,
    is_observation_configured,
    load_locations,
    load_settings,
    validate_location_entry,
)
from data_collector.validation import validate_coordinates


class TestConfigAndCanonicalIds(unittest.TestCase):
    def test_default_locations_file_contains_exact_canonical_mappings(self):
        locations = load_locations()
        self.assertEqual(len(locations), 5)

        expected = {
            "loc-northridge": ("st-nr-01", "Northridge Valley"),
            "loc-harborfront": ("st-hf-01", "Harborfront District"),
            "loc-cedarwood": ("st-cw-01", "Cedarwood Heights"),
            "loc-civic": ("st-mc-01", "Metro Civic Center"),
            "loc-pinecrest": ("st-pb-01", "Pinecrest Basin"),
        }
        actual = {
            item["location_id"]: (item["station_id"], item["location_name"])
            for item in locations
        }
        self.assertEqual(actual, expected)
        self.assertEqual(set(CANONICAL_LOCATIONS.keys()), set(expected.keys()))

        # Unverified stations must remain honestly marked as unconfigured.
        for item in locations:
            self.assertIsNone(item["openaq_location_id"])
            self.assertIsNone(item["lat"])
            self.assertIsNone(item["lon"])
            self.assertFalse(item["configured"])
            self.assertFalse(is_observation_configured(item))
            self.assertFalse(is_forecast_configured(item))

    def test_rejects_mismatched_canonical_station_id(self):
        with self.assertRaises(ValueError):
            validate_location_entry({
                "location_id": "loc-northridge",
                "station_id": "st-hf-01",
                "location_name": "Northridge Valley",
            })

    def test_rejects_identical_location_and_station_ids(self):
        with self.assertRaises(ValueError):
            validate_location_entry({
                "location_id": "custom-loc",
                "station_id": "custom-loc",
                "location_name": "Custom",
            })

    def test_rejects_duplicate_ids_in_config_file(self):
        payload = {
            "locations": [
                {
                    "location_id": "loc-northridge",
                    "station_id": "st-nr-01",
                    "location_name": "Northridge Valley",
                    "lat": None,
                    "lon": None,
                    "openaq_location_id": None,
                },
                {
                    "location_id": "loc-northridge",
                    "station_id": "st-nr-01",
                    "location_name": "Northridge Duplicate",
                    "lat": None,
                    "lon": None,
                    "openaq_location_id": None,
                },
            ]
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            json.dump(payload, tmp)
            tmp_path = tmp.name
        try:
            with self.assertRaises(ValueError):
                load_locations(tmp_path)
        finally:
            os.unlink(tmp_path)

    def test_invalid_coordinates_rejected(self):
        invalid_pairs = [
            (91.0, 77.0),
            (-91.0, 77.0),
            (28.0, 181.0),
            (28.0, -181.0),
            (True, 77.0),
            (28.0, False),
            ("28.0", 77.0),
            (float("nan"), 77.0),
            (28.0, float("inf")),
            (28.0, None),
            (None, 77.0),
        ]
        for lat, lon in invalid_pairs:
            with self.subTest(lat=lat, lon=lon):
                with self.assertRaises(ValueError):
                    validate_coordinates(lat, lon, allow_none=True)

    def test_invalid_openaq_location_id_rejected(self):
        for bad_id in (True, -5, 0, "abc", 12.5):
            with self.subTest(openaq_location_id=bad_id):
                with self.assertRaises(ValueError):
                    validate_location_entry({
                        "location_id": "loc-northridge",
                        "station_id": "st-nr-01",
                        "location_name": "Northridge Valley",
                        "openaq_location_id": bad_id,
                    })

    def test_aws_region_and_settings_defaults_and_overrides(self):
        with patch.dict(os.environ, {}, clear=True):
            settings = load_settings()
            self.assertEqual(settings["aws_region"], "ap-southeast-2")
            self.assertEqual(settings["readings_table"], "AirQualityReadings")
            self.assertEqual(settings["forecasts_table"], "AirQualityForecasts")
            self.assertEqual(settings["log_level"], "INFO")

        with patch.dict(
            os.environ,
            {
                "AWS_REGION": "ap-southeast-2",
                "DYNAMODB_READINGS_TABLE": "CustomReadings",
                "DYNAMODB_FORECASTS_TABLE": "CustomForecasts",
                "LOG_LEVEL": "debug",
                "FORECAST_HOURS": "24",
            },
            clear=True,
        ):
            settings = load_settings()
            self.assertEqual(settings["aws_region"], "ap-southeast-2")
            self.assertEqual(settings["readings_table"], "CustomReadings")
            self.assertEqual(settings["forecasts_table"], "CustomForecasts")
            self.assertEqual(settings["log_level"], "DEBUG")
            self.assertEqual(settings["forecast_hours"], 24)


if __name__ == "__main__":
    unittest.main()
