"""Tests for EPA PM2.5/PM10 AQI estimator, configurable station registry, and server enhancements."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from infrastructure.integration.aqi_calculator import (
    calculate_pm10_subindex,
    calculate_pm25_subindex,
    enrich_forecast_with_aqi,
    enrich_observation_with_aqi,
    estimate_aqi_from_pm,
)
from infrastructure.integration.local_app_server import LocalAppContext, create_server
from infrastructure.integration.station_registry import (
    StationRegistryError,
    load_station_registry,
    validate_station_registry,
)

_NO_PROXY = build_opener(ProxyHandler({}))


def _get(url: str) -> tuple[int, dict]:
    try:
        with _NO_PROXY.open(Request(url), timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except HTTPError as err:
        with err:
            return err.code, json.loads(err.read().decode("utf-8"))


class TestAqiEstimatorAndRegistry(unittest.TestCase):
    def test_epa_2024_pm25_breakpoints(self) -> None:
        self.assertEqual(calculate_pm25_subindex(0.0), 0)
        self.assertEqual(calculate_pm25_subindex(9.0), 50)
        self.assertEqual(calculate_pm25_subindex(9.1), 51)
        self.assertEqual(calculate_pm25_subindex(35.4), 100)
        self.assertEqual(calculate_pm25_subindex(55.4), 150)
        self.assertEqual(calculate_pm25_subindex(125.4), 200)
        self.assertEqual(calculate_pm25_subindex(225.4), 300)
        self.assertEqual(calculate_pm25_subindex(325.4), 500)
        self.assertEqual(calculate_pm25_subindex(500.0), 500)

    def test_epa_pm10_breakpoints_and_max_selection(self) -> None:
        self.assertEqual(calculate_pm10_subindex(0), 0)
        self.assertEqual(calculate_pm10_subindex(54), 50)
        self.assertEqual(calculate_pm10_subindex(154), 100)
        self.assertEqual(calculate_pm10_subindex(254), 150)
        self.assertEqual(calculate_pm10_subindex(604), 500)

        aqi, src = estimate_aqi_from_pm(9.0, 154)
        self.assertEqual(aqi, 100)  # max(50, 100)
        self.assertEqual(src, "estimated_from_pm_us_epa")

        aqi_pm25_only, src2 = estimate_aqi_from_pm(35.4, None)
        self.assertEqual(aqi_pm25_only, 100)
        self.assertEqual(src2, "estimated_from_pm_us_epa")

    def test_invalid_or_missing_pm_returns_none(self) -> None:
        for bad in (None, -5.0, float("nan"), float("inf"), True, "12.3"):
            with self.subTest(bad=bad):
                self.assertIsNone(calculate_pm25_subindex(bad))
        self.assertEqual(estimate_aqi_from_pm(None, None), (None, "unavailable"))

    def test_enrichment_never_overwrites_upstream_aqi(self) -> None:
        obs, src = enrich_observation_with_aqi({"aqi": 88, "pm25": 99.0, "pm10": 200.0})
        self.assertEqual(obs["aqi"], 88)
        self.assertEqual(src, "upstream_observed")

        fc, fsrc = enrich_forecast_with_aqi({"predicted_aqi": 72, "pm25": 120.0})
        self.assertEqual(fc["predicted_aqi"], 72)
        self.assertEqual(fsrc, "upstream_forecast")

        fc_est, fsrc_est = enrich_forecast_with_aqi({"predicted_aqi": None, "pm25": 35.4, "pm10": None})
        self.assertEqual(fc_est["predicted_aqi"], 100)
        self.assertEqual(fsrc_est, "estimated_from_pm_us_epa")

    def test_station_registry_template_and_validation(self) -> None:
        reg = load_station_registry()
        self.assertEqual(reg["total_locations"], 5)
        self.assertEqual(reg["configured_count"], 0)
        self.assertEqual(reg["unconfigured_count"], 5)
        expected_ids = {"loc-northridge", "loc-harborfront", "loc-cedarwood", "loc-civic", "loc-pinecrest"}
        self.assertEqual({e["location_id"] for e in reg["locations"]}, expected_ids)

        # Reject configured=true without coordinates/openaq_location_id
        with self.assertRaises(StationRegistryError):
            validate_station_registry(
                {"locations": [{"location_id": "loc-a", "station_id": "st-a", "configured": True, "lat": None, "lon": None, "openaq_location_id": None}]}
            )
        # Reject duplicate location_id
        with self.assertRaises(StationRegistryError):
            validate_station_registry(
                {
                    "locations": [
                        {"location_id": "loc-a", "station_id": "st-1", "configured": False},
                        {"location_id": "loc-a", "station_id": "st-2", "configured": False},
                    ]
                }
            )

    def test_estimate_aqi_flag_unlocks_member3_recommendations_and_config_route(self) -> None:
        now = datetime.now(timezone.utc)
        base_hour = now.replace(minute=0, second=0, microsecond=0)
        iso = lambda dt: dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")
        ctx = LocalAppContext(seed_demo=True, estimate_aqi=True, stream=io.StringIO())
        # Inject realistic Member 2 forecasts (predicted_aqi=None, valid PM2.5) for loc-pinecrest
        ctx.collector.save_hourly_forecasts(
            [
                {
                    "location_id": "loc-pinecrest",
                    "forecast_time": iso(base_hour + timedelta(hours=h)),
                    "updated_at": iso(now - timedelta(minutes=10)),
                    "predicted_aqi": None,
                    "pm25": pm25,
                    "pm10": None,
                }
                for h, pm25 in [(1, 50.0), (2, 35.4), (3, 18.0), (4, 28.0), (5, 45.0), (6, 60.0)]
            ],
            reference_time=now,
        )
        server = create_server("127.0.0.1", 0, ctx)
        host, port = server.server_address
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://{host}:{port}"
            st, cfg = _get(f"{base}/config/stations")
            self.assertEqual(st, 200)
            self.assertEqual(cfg["total_locations"], 5)
            self.assertEqual(cfg["configured_count"], 0)

            # No-params /stations computes real freshness (loc-civic is 75 min old -> aging!)
            st, all_st = _get(f"{base}/stations?format=frontend")
            self.assertEqual(st, 200)
            by_id = {s["stationId"]: s for s in all_st["stations"]}
            self.assertEqual(by_id["st-mc-01"]["freshness"], "aging")
            self.assertEqual(by_id["st-nr-01"]["freshness"], "recent")

            # Member 3 recommendations now succeeds using EPA PM2.5-estimated AQI!
            st, rec = _get(f"{base}/recommendations?locationId=loc-pinecrest&hours=6")
            self.assertEqual(st, 200)
            self.assertEqual(rec["aqiSource"], "estimated_from_pm_us_epa")
            self.assertIn("aqiLimitation", rec)
            self.assertTrue(rec["recommendation"]["hasSufficientData"])
            self.assertEqual(rec["recommendation"]["primaryWindow"]["expectedAqi"], calculate_pm25_subindex(18.0))
        finally:
            server.shutdown()
            server.server_close()
            ctx.close()


if __name__ == "__main__":
    unittest.main()
