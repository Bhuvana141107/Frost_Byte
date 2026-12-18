from datetime import datetime, timedelta, timezone
import unittest

from src.analyzer import format_utc_timestamp
from src.recommender import ForecastUnavailableError, recommend_clear_air_window


class TestRecommender(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 12, 18, 6, 30, 0, tzinfo=timezone.utc)
        self.updated_at = "2026-12-18T06:00:00Z"

    def _build_forecasts(self, aqi_by_hour: dict[int, float | None], updated_at: str | None = None):
        base = self.now.replace(minute=0, second=0, microsecond=0)
        items = []
        for offset, aqi in aqi_by_hour.items():
            items.append(
                {
                    "location_id": "Ground A",
                    "forecast_time": format_utc_timestamp(base + timedelta(hours=offset)),
                    "predicted_aqi": aqi,
                    "updated_at": updated_at if updated_at is not None else self.updated_at,
                }
            )
        return items

    def test_selects_lowest_forecast_window(self) -> None:
        forecasts = self._build_forecasts(
            {
                1: 155,
                2: 140,
                3: 110,  # 09:00-10:00
                4: 125,
                5: 145,
                6: 165,
            }
        )
        result = recommend_clear_air_window(forecasts, reference_time=self.now)
        self.assertEqual(result.start, "09:00")
        self.assertEqual(result.end, "10:00")
        self.assertEqual(result.forecast_aqi, 110)
        self.assertEqual(result.assessment, "Relatively better")
        self.assertEqual(result.forecast_updated_at, self.updated_at)
        self.assertNotIn("guaranteed safe", result.assessment.lower())
        self.assertIn("not guaranteed safe", result.reason.lower())

    def test_selects_best_continuous_two_hour_window_skipping_gaps(self) -> None:
        forecasts = self._build_forecasts(
            {
                1: 100,
                2: None,  # gap breaks 1-2 window
                3: 115,
                4: 125,   # continuous 2h avg = 120
                5: 150,
                6: 160,
            }
        )
        result = recommend_clear_air_window(
            forecasts, reference_time=self.now, window_hours=2
        )
        self.assertEqual(result.start, "09:00")
        self.assertEqual(result.end, "11:00")
        self.assertEqual(result.forecast_aqi, 120)

    def test_missing_or_empty_forecasts_raise_unavailable(self) -> None:
        with self.assertRaises(ForecastUnavailableError):
            recommend_clear_air_window([], reference_time=self.now)

        all_null = self._build_forecasts({1: None, 2: None, 3: None, 4: None})
        with self.assertRaises(ForecastUnavailableError):
            recommend_clear_air_window(all_null, reference_time=self.now)

    def test_insufficient_forecasts_raise_unavailable(self) -> None:
        forecasts = self._build_forecasts({1: 110, 2: 120})
        with self.assertRaises(ForecastUnavailableError):
            recommend_clear_air_window(forecasts, reference_time=self.now)

    def test_stale_forecasts_raise_unavailable(self) -> None:
        stale_upd = "2026-12-17T20:00:00Z"
        forecasts = self._build_forecasts(
            {1: 130, 2: 110, 3: 120, 4: 140}, updated_at=stale_upd
        )
        with self.assertRaises(ForecastUnavailableError):
            recommend_clear_air_window(forecasts, reference_time=self.now)


if __name__ == "__main__":
    unittest.main()
