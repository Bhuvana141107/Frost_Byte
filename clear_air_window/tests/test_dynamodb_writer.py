from decimal import Decimal
import unittest
from unittest.mock import MagicMock

from tests._dependency_stubs import ensure_dependency_stubs

ensure_dependency_stubs()

from botocore.exceptions import ClientError  # noqa: E402

from data_collector.dynamodb_writer import DynamoWriter, _convert_numbers  # noqa: E402


def _make_observation(pm25=25.5, pm10=50.0, ts="2026-12-19T10:00:00Z"):
    return {
        "station_id": "st-nr-01",
        "timestamp": ts,
        "location": "loc-northridge",
        "station_name": "Northridge Valley",
        "lat": 28.61,
        "lon": 77.21,
        "aqi": None,
        "pm25": pm25,
        "pm10": pm10,
    }


def _make_forecast(hour=12, pm25=22.5, pm10=45.0):
    return {
        "location_id": "loc-northridge",
        "forecast_time": f"2026-12-19T{hour:02d}:00:00Z",
        "updated_at": "2026-12-19T10:00:00Z",
        "predicted_aqi": None,
        "pm25": pm25,
        "pm10": pm10,
    }


class TestDynamoWriter(unittest.TestCase):
    def test_convert_numbers_preserves_null_and_bool_and_handles_non_finite(self):
        converted = _convert_numbers({
            "float_val": 12.34,
            "int_val": 7,
            "null_val": None,
            "bool_val": True,
            "nan_val": float("nan"),
            "inf_val": float("inf"),
        })
        self.assertEqual(converted["float_val"], Decimal("12.34"))
        self.assertEqual(converted["int_val"], 7)
        self.assertIsNone(converted["null_val"])
        self.assertIs(converted["bool_val"], True)
        self.assertIsNone(converted["nan_val"])
        self.assertIsNone(converted["inf_val"])

    def test_put_observation_preserves_null_and_uses_condition_expression(self):
        table = MagicMock()
        resource = MagicMock()
        resource.Table.return_value = table
        writer = DynamoWriter("ap-southeast-2", "AirQualityReadings", "AirQualityForecasts", dynamodb_resource=resource)

        written = writer.put_observation(_make_observation(pm25=None, pm10=41.2))
        self.assertTrue(written)
        call_kwargs = table.put_item.call_args.kwargs
        self.assertIn("ConditionExpression", call_kwargs)
        self.assertIn("aqi", call_kwargs["Item"])
        self.assertIsNone(call_kwargs["Item"]["aqi"])
        self.assertIsNone(call_kwargs["Item"]["pm25"])
        self.assertEqual(call_kwargs["Item"]["pm10"], Decimal("41.2"))

    def test_put_observation_skips_duplicate_on_conditional_check_failed(self):
        table = MagicMock()
        table.put_item.side_effect = ClientError(
            {"Error": {"Code": "ConditionalCheckFailedException", "Message": "exists"}},
            "PutItem",
        )
        resource = MagicMock()
        resource.Table.return_value = table
        writer = DynamoWriter("ap-southeast-2", "AirQualityReadings", "AirQualityForecasts", dynamodb_resource=resource)

        self.assertFalse(writer.put_observation(_make_observation()))

    def test_put_observation_raises_on_other_dynamodb_error(self):
        table = MagicMock()
        table.put_item.side_effect = ClientError(
            {"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "throttled"}},
            "PutItem",
        )
        resource = MagicMock()
        resource.Table.return_value = table
        writer = DynamoWriter("ap-southeast-2", "AirQualityReadings", "AirQualityForecasts", dynamodb_resource=resource)

        with self.assertRaises(ClientError):
            writer.put_observation(_make_observation())

    def test_put_forecasts_retries_unprocessed_items_and_deduplicates(self):
        resource = MagicMock()
        item1 = _make_forecast(hour=12, pm10=None)
        item1_dup = _make_forecast(hour=12, pm10=48.0)
        item2 = _make_forecast(hour=13, pm10=50.0)

        retry_entry = {"PutRequest": {"Item": _convert_numbers(item2)}}
        resource.batch_write_item.side_effect = [
            {"UnprocessedItems": {"AirQualityForecasts": [retry_entry]}},
            {"UnprocessedItems": {}},
        ]
        sleeps = []
        writer = DynamoWriter(
            "ap-southeast-2",
            "AirQualityReadings",
            "AirQualityForecasts",
            dynamodb_resource=resource,
            sleep_fn=sleeps.append,
        )

        written = writer.put_forecasts([item1, item1_dup, item2])
        self.assertEqual(written, 2)
        self.assertEqual(resource.batch_write_item.call_count, 2)
        self.assertEqual(len(sleeps), 1)
        # First call must contain only 2 deduplicated items, keeping the more complete hour=12 record.
        first_batch = resource.batch_write_item.call_args_list[0].kwargs["RequestItems"]["AirQualityForecasts"]
        self.assertEqual(len(first_batch), 2)
        self.assertEqual(first_batch[0]["PutRequest"]["Item"]["pm10"], Decimal("48.0"))

    def test_put_forecasts_raises_when_unprocessed_items_exhaust_retries(self):
        resource = MagicMock()
        item = _make_forecast(hour=12)
        stuck = {"PutRequest": {"Item": _convert_numbers(item)}}
        resource.batch_write_item.return_value = {"UnprocessedItems": {"AirQualityForecasts": [stuck]}}

        writer = DynamoWriter(
            "ap-southeast-2",
            "AirQualityReadings",
            "AirQualityForecasts",
            dynamodb_resource=resource,
            max_retries=2,
            sleep_fn=lambda _: None,
        )

        with self.assertRaises(RuntimeError):
            writer.put_forecasts([item])
        self.assertEqual(resource.batch_write_item.call_count, 3)

    def test_batch_write_chunks_records_at_25(self):
        resource = MagicMock()
        resource.batch_write_item.return_value = {"UnprocessedItems": {}}
        writer = DynamoWriter("ap-southeast-2", "AirQualityReadings", "AirQualityForecasts", dynamodb_resource=resource)

        # 30 unique forecast hours (across two days)
        records = [
            {
                "location_id": "loc-northridge",
                "forecast_time": f"2026-12-{19 + i // 24:02d}T{i % 24:02d}:00:00Z",
                "updated_at": "2026-12-19T10:00:00Z",
                "predicted_aqi": None,
                "pm25": float(i),
                "pm10": float(i + 10),
            }
            for i in range(30)
        ]

        written = writer.put_forecasts(records)
        self.assertEqual(written, 30)
        self.assertEqual(resource.batch_write_item.call_count, 2)
        batch1 = resource.batch_write_item.call_args_list[0].kwargs["RequestItems"]["AirQualityForecasts"]
        batch2 = resource.batch_write_item.call_args_list[1].kwargs["RequestItems"]["AirQualityForecasts"]
        self.assertEqual(len(batch1), 25)
        self.assertEqual(len(batch2), 5)


if __name__ == "__main__":
    unittest.main()
