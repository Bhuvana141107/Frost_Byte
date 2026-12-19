from datetime import datetime, timezone
from decimal import Decimal
import unittest

from src.analyzer import (
    analyze_station_reading,
    calculate_data_age_minutes,
    classify_freshness,
    compare_stations,
    normalize_numeric,
)


class TestAnalyzer(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 18, 9, 10, 0, tzinfo=timezone.utc)

    def test_freshness_classification(self) -> None:
        self.assertEqual(
            classify_freshness("2026-12-18T09:00:00Z", reference_time=self.now),
            "Fresh",
        )
        self.assertEqual(
            classify_freshness("2026-12-18T08:10:00Z", reference_time=self.now),
            "Delayed",
        )
        self.assertEqual(
            classify_freshness("2026-12-18T06:00:00Z", reference_time=self.now),
            "Stale",
        )
        self.assertEqual(
            classify_freshness(None, reference_time=self.now),
            "Unknown",
        )
        self.assertEqual(
            classify_freshness("not-a-timestamp", reference_time=self.now),
            "Unknown",
        )
        # Future observation beyond clock-skew tolerance -> Unknown
        self.assertEqual(
            classify_freshness("2026-12-18T11:00:00Z", reference_time=self.now),
            "Unknown",
        )

    def test_calculate_data_age_minutes(self) -> None:
        age = calculate_data_age_minutes("2026-12-18T09:00:00Z", reference_time=self.now)
        self.assertEqual(age, 10)
        self.assertIsNone(calculate_data_age_minutes(None, reference_time=self.now))

    def test_missing_aqi_never_becomes_zero(self) -> None:
        self.assertIsNone(normalize_numeric(None))
        self.assertIsNone(normalize_numeric(""))
        self.assertIsNone(normalize_numeric(float("nan")))
        self.assertEqual(normalize_numeric(Decimal("112")), 112)
        self.assertEqual(normalize_numeric(Decimal("45.5")), 45.5)

        analyzed = analyze_station_reading(
            {
                "station_id": "ST003",
                "station_name": "Guindy",
                "lat": 13.0067,
                "lon": 80.2206,
                "aqi": None,
                "timestamp": "2026-12-18T09:00:00Z",
            },
            user_lat=13.0827,
            user_lon=80.2707,
            reference_time=self.now,
        )
        self.assertIsNone(analyzed["aqi"])
        self.assertNotEqual(analyzed["aqi"], 0)
        self.assertEqual(analyzed["freshness"], "Fresh")

    def test_station_comparison_prioritizes_fresh_over_stale_and_filters_forecasts(self) -> None:
        readings = [
            {
                "station_id": "ST_STALE",
                "station_name": "Stale Closest",
                "lat": 13.0827,
                "lon": 80.2707,
                "aqi": 50,
                "timestamp": "2026-12-18T04:00:00Z",
            },
            {
                "station_id": "ST_FRESH",
                "station_name": "Fresh Station",
                "lat": 13.05,
                "lon": 80.25,
                "aqi": 112,
                "timestamp": "2026-12-18T09:00:00Z",
            },
            {
                "station_id": "ST_MISSING_AQI",
                "station_name": "Fresh Missing AQI",
                "lat": 13.08,
                "lon": 80.27,
                "aqi": None,
                "timestamp": "2026-12-18T09:05:00Z",
            },
            {
                "station_id": "FC_01",
                "record_type": "forecast",
                "predicted_aqi": 90,
            },
        ]

        result = compare_stations(
            readings,
            user_lat=13.0827,
            user_lon=80.2707,
            reference_time=self.now,
        )
        ids = [s["station_id"] for s in result]
        self.assertEqual(ids, ["ST_FRESH", "ST_MISSING_AQI", "ST_STALE"])
        self.assertNotIn("FC_01", ids)


if __name__ == "__main__":
    unittest.main()
