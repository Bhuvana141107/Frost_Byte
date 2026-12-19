import unittest
from unittest.mock import MagicMock, patch

from tests._dependency_stubs import ensure_dependency_stubs

ensure_dependency_stubs()

import requests  # noqa: E402

from data_collector import openaq_collector  # noqa: E402
from data_collector.validation import validate_observation_record  # noqa: E402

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


def _mock_response(payload, status_code=200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.raise_for_status.return_value = None
    return resp


class TestOpenAQCollector(unittest.TestCase):
    def test_successful_observation_with_canonical_ids(self):
        meta_resp = _mock_response({
            "results": [{
                "name": "External OpenAQ Station Name",
                "coordinates": {"latitude": 28.6139, "longitude": 77.209},
            }]
        })
        latest_resp = _mock_response({
            "results": [
                {
                    "parameter": {"name": "pm25"},
                    "value": 42.5,
                    "datetime": {"utc": "2026-12-19T15:30:00+05:30"},
                },
                {
                    "parameter": {"name": "pm10"},
                    "value": 85.0,
                    "datetime": {"utc": "2026-12-19T10:00:00Z"},
                },
                {
                    "parameter": {"name": "no2"},
                    "value": 18.2,
                    "datetime": {"utc": "2026-12-19T10:00:00Z"},
                },
            ]
        })

        with patch.object(openaq_collector.requests, "get", side_effect=[meta_resp, latest_resp]):
            record = openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="test-key")

        self.assertIsNotNone(record)
        self.assertTrue(validate_observation_record(record))
        # Canonical IDs must never be replaced by the external OpenAQ ID (2178).
        self.assertEqual(record["station_id"], "st-nr-01")
        self.assertNotEqual(record["station_id"], "2178")
        self.assertEqual(record["location"], "loc-northridge")
        self.assertEqual(record["station_name"], "Northridge Valley")
        self.assertEqual(record["external_station_id"], "2178")
        self.assertEqual(record["timestamp"], "2026-12-19T10:00:00Z")
        self.assertEqual(record["lat"], 28.6139)
        self.assertEqual(record["lon"], 77.209)
        self.assertIsNone(record["aqi"])
        self.assertEqual(record["pm25"], 42.5)
        self.assertEqual(record["pm10"], 85.0)
        self.assertEqual(record["additional_pollutants"], {"no2": 18.2})

    def test_resolves_parameter_via_sensors_id_map(self):
        meta_resp = _mock_response({
            "results": [{
                "name": "External Sensor Station",
                "sensors": [
                    {"id": 101, "parameter": {"name": "pm25"}},
                    {"id": 102, "parameter": {"name": "pm10"}},
                ],
            }]
        })
        latest_resp = _mock_response({
            "results": [
                {"sensorsId": 101, "value": 33.4, "datetime": {"utc": "2026-12-19T10:00:00Z"}},
                {"sensorsId": 102, "value": 64.1, "datetime": {"utc": "2026-12-19T10:00:00Z"}},
            ]
        })

        with patch.object(openaq_collector.requests, "get", side_effect=[meta_resp, latest_resp]):
            record = openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="test-key")

        self.assertEqual(record["pm25"], 33.4)
        self.assertEqual(record["pm10"], 64.1)

    def test_missing_pollutant_measurements_and_invalid_values(self):
        meta_resp = _mock_response({"results": [{}]})
        latest_resp = _mock_response({
            "results": [
                {"parameter": {"name": "pm25"}, "value": -999, "datetime": {"utc": "2026-12-19T10:00:00Z"}},
                {"parameter": {"name": "o3"}, "value": 12.0, "datetime": {"utc": "2026-12-19T10:00:00Z"}},
            ]
        })

        with patch.object(openaq_collector.requests, "get", side_effect=[meta_resp, latest_resp]):
            record = openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="test-key")

        self.assertIsNotNone(record)
        self.assertIsNone(record["pm25"])
        self.assertIsNone(record["pm10"])
        self.assertIsNone(record["aqi"])

    def test_empty_and_invalid_timestamp_responses(self):
        meta_resp = _mock_response({"results": []})
        empty_latest = _mock_response({"results": []})
        with patch.object(openaq_collector.requests, "get", side_effect=[meta_resp, empty_latest]):
            self.assertIsNone(openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="test-key"))

        bad_ts_latest = _mock_response({
            "results": [
                {"parameter": {"name": "pm25"}, "value": 10.0, "datetime": {"utc": "invalid-ts"}},
            ]
        })
        with patch.object(openaq_collector.requests, "get", side_effect=[meta_resp, bad_ts_latest]):
            self.assertIsNone(openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="test-key"))

    def test_timeout_and_authentication_failure(self):
        with patch.object(
            openaq_collector.requests,
            "get",
            side_effect=requests.exceptions.Timeout("timed out"),
        ):
            with self.assertRaises(requests.exceptions.Timeout):
                openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="test-key")

        auth_resp = MagicMock()
        auth_resp.status_code = 401
        auth_err = requests.exceptions.HTTPError("401 Unauthorized", response=auth_resp)
        auth_resp.raise_for_status.side_effect = auth_err
        with patch.object(openaq_collector.requests, "get", return_value=auth_resp):
            with self.assertRaises(requests.exceptions.HTTPError):
                openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="bad-key")

    def test_invalid_api_response_structure_and_json(self):
        bad_json_resp = MagicMock()
        bad_json_resp.raise_for_status.return_value = None
        bad_json_resp.json.side_effect = ValueError("No JSON object")
        with patch.object(openaq_collector.requests, "get", return_value=bad_json_resp):
            with self.assertRaises(ValueError):
                openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="test-key")

        bad_shape_resp = _mock_response({"results": "not-a-list"})
        with patch.object(openaq_collector.requests, "get", return_value=bad_shape_resp):
            with self.assertRaises(ValueError):
                openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="test-key")

    def test_unconfigured_station_skips_api_call(self):
        unconfigured = dict(SAMPLE_LOCATION, openaq_location_id=None, configured=False)
        with patch.object(openaq_collector.requests, "get") as mock_get:
            result = openaq_collector.collect_station_observation(unconfigured, api_key="test-key")
        self.assertIsNone(result)
        mock_get.assert_not_called()

    def test_missing_or_placeholder_api_key_raises(self):
        with self.assertRaises(RuntimeError):
            openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="")
        with self.assertRaises(RuntimeError):
            openaq_collector.collect_station_observation(SAMPLE_LOCATION, api_key="replace_me")

    def test_deduplicate_observations_prefers_more_complete_record(self):
        rec_incomplete = {
            "station_id": "st-nr-01",
            "timestamp": "2026-12-19T10:00:00Z",
            "location": "loc-northridge",
            "station_name": "Northridge Valley",
            "lat": 28.61,
            "lon": 77.21,
            "aqi": None,
            "pm25": 40.0,
            "pm10": None,
        }
        rec_complete = dict(rec_incomplete, pm10=78.0)
        deduped = openaq_collector.deduplicate_observations([rec_incomplete, rec_complete])
        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0]["pm10"], 78.0)


if __name__ == "__main__":
    unittest.main()
