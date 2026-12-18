from decimal import Decimal
import unittest

from src.analyzer import compare_stations
from src.repository import DynamoDBRepository, RepositoryError


class _FakeTable:
    def __init__(self, scan_pages=None, query_items=None, fail=False) -> None:
        self._scan_pages = scan_pages or [{"Items": []}]
        self._query_items = query_items or []
        self._fail = fail
        self._scan_calls = 0

    def scan(self, **kwargs):
        if self._fail:
            raise RuntimeError("DynamoDB connection error")
        idx = self._scan_calls
        self._scan_calls += 1
        return self._scan_pages[idx]

    def query(self, **kwargs):
        if self._fail:
            raise RuntimeError("DynamoDB query error")
        return {"Items": self._query_items}


class _FakeDynamoResource:
    def __init__(self, tables):
        self._tables = tables

    def Table(self, name: str):
        return self._tables[name]


class TestDynamoDBRepository(unittest.TestCase):
    def test_reads_latest_station_and_handles_decimals(self) -> None:
        readings_table = _FakeTable(
            scan_pages=[
                {
                    "Items": [
                        {
                            "station_id": "ST001",
                            "station_name": "Station A",
                            "location": "Chennai",
                            "lat": Decimal("13.0827"),
                            "lon": Decimal("80.2707"),
                            "aqi": Decimal("130"),
                            "timestamp": "2026-12-18T08:00:00Z",
                        }
                    ],
                    "LastEvaluatedKey": {"station_id": "ST001"},
                },
                {
                    "Items": [
                        {
                            "station_id": "ST001",
                            "station_name": "Station A",
                            "location": "Chennai",
                            "lat": Decimal("13.0827"),
                            "lon": Decimal("80.2707"),
                            "aqi": Decimal("112"),
                            "timestamp": "2026-12-18T09:00:00Z",
                        }
                    ]
                },
            ]
        )
        fake_resource = _FakeDynamoResource(
            {
                "AirQualityReadings": readings_table,
                "AirQualityForecasts": _FakeTable(),
            }
        )
        repo = DynamoDBRepository(
            region_name="ap-south-1",
            readings_table_name="AirQualityReadings",
            forecasts_table_name="AirQualityForecasts",
            dynamodb_resource=fake_resource,
        )

        latest = repo.get_stations_with_latest_readings(location="Chennai")
        self.assertEqual(len(latest), 1)
        self.assertEqual(latest[0]["timestamp"], "2026-12-18T09:00:00Z")

        analyzed = compare_stations(latest, user_lat=13.0827, user_lon=80.2707)
        self.assertEqual(analyzed[0]["aqi"], 112)
        self.assertEqual(analyzed[0]["distance_km"], 0.0)

    def test_wraps_storage_errors_as_repository_error(self) -> None:
        fake_resource = _FakeDynamoResource(
            {
                "AirQualityReadings": _FakeTable(fail=True),
                "AirQualityForecasts": _FakeTable(fail=True),
            }
        )
        repo = DynamoDBRepository(
            region_name="ap-south-1",
            readings_table_name="AirQualityReadings",
            forecasts_table_name="AirQualityForecasts",
            dynamodb_resource=fake_resource,
        )
        with self.assertRaises(RepositoryError):
            repo.get_stations_with_latest_readings()


if __name__ == "__main__":
    unittest.main()
