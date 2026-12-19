"""End-to-end local HTTP tests for infrastructure/integration/local_app_server.py.

Probes the live local HTTP server over loopback using stdlib urllib.request in
both empty-table mode and clearly labeled `--seed-demo` mode. Does NOT hit AWS.
"""

from __future__ import annotations

import io
import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from infrastructure.integration.local_app_server import LocalAppContext, create_server

_NO_PROXY_OPENER = build_opener(ProxyHandler({}))


def _http_get(
    base_url: str,
    path: str,
    method: str = "GET",
    body: dict | None = None,
) -> tuple[int, dict, dict]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = Request(f"{base_url}{path}", data=data, headers=headers, method=method)
    try:
        with _NO_PROXY_OPENER.open(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8")), dict(resp.headers)
    except HTTPError as err:
        with err:
            return err.code, json.loads(err.read().decode("utf-8")), dict(err.headers)


class TestLocalAppServer(unittest.TestCase):
    def _start(self, *, seed_demo: bool):
        buf = io.StringIO()
        ctx = LocalAppContext(seed_demo=seed_demo, stream=buf)
        server = create_server("127.0.0.1", 0, ctx)
        host, port = server.server_address
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return f"http://{host}:{port}", server, ctx, buf

    def test_empty_mode_returns_honest_404s_and_null_observation(self) -> None:
        base, server, ctx, _ = self._start(seed_demo=False)
        try:
            st, health, _ = _http_get(base, "/health")
            self.assertEqual(st, 200)
            self.assertFalse(health["aws_deployed"])
            self.assertEqual(health["tables"]["AirQualityReadings"], 0)

            st, body, _ = _http_get(base, "/stations?location=loc-northridge")
            self.assertEqual(st, 404)
            self.assertEqual(body["error"]["code"], "DATA_NOT_AVAILABLE")

            st, body, _ = _http_get(base, "/recommendations?location=loc-northridge")
            self.assertEqual(st, 404)
            self.assertEqual(body["error"]["code"], "FORECAST_UNAVAILABLE")

            st, body, _ = _http_get(base, "/air-quality?locationId=loc-northridge")
            self.assertEqual(st, 200)
            self.assertIsNone(body["observation"])
        finally:
            server.shutdown()
            server.server_close()
            ctx.close()

    def test_seeded_mode_serves_contract_and_frontend_formats_over_http(self) -> None:
        base, server, ctx, _ = self._start(seed_demo=True)
        try:
            # CORS preflight
            st, _, headers = _http_get(base, "/stations", method="OPTIONS")
            self.assertEqual(st, 200)
            self.assertEqual(headers.get("Access-Control-Allow-Origin"), "*")

            # API_CONTRACT.md snake_case
            st, body, _ = _http_get(base, "/stations?location=loc-northridge")
            self.assertEqual(st, 200)
            self.assertTrue(body["success"])
            self.assertEqual(body["stations"][0]["station_id"], "st-nr-01")
            self.assertEqual(body["stations"][0]["freshness"], "Fresh")

            # Member 1 camelCase with coordinates
            st, body, _ = _http_get(
                base, "/stations?locationId=loc-northridge&latitude=47.6205&longitude=-122.3493"
            )
            self.assertEqual(st, 200)
            self.assertEqual(body["stations"][0]["stationId"], "st-nr-01")
            self.assertEqual(body["stations"][0]["freshness"], "recent")
            self.assertEqual(body["stations"][0]["distanceKm"], 0.0)

            # Member 1 /air-quality
            st, body, _ = _http_get(base, "/air-quality?locationId=loc-northridge")
            self.assertEqual(st, 200)
            self.assertEqual(body["observation"]["aqi"], 94)
            self.assertEqual(body["observation"]["locationId"], "loc-northridge")

            # Member 1 /recommendations with numeric AQI (best eligible slot in 12h horizon is 84)
            st, body, _ = _http_get(base, "/recommendations?locationId=loc-northridge&hours=6")
            self.assertEqual(st, 200)
            self.assertEqual(len(body["hourlyForecast"]), 6)
            self.assertEqual(body["recommendation"]["primaryWindow"]["expectedAqi"], 84)

            # Member 1 /recommendations when predicted_aqi is NULL (mirrors Open-Meteo gap)
            st, body, _ = _http_get(base, "/recommendations?locationId=loc-pinecrest&hours=6")
            self.assertEqual(st, 200)
            self.assertEqual(len(body["hourlyForecast"]), 6)
            self.assertIsNone(body["hourlyForecast"][0]["aqi"])
            self.assertNotIn("recommendation", body)

            # Contract mode returns honest 404 when predicted_aqi is all NULL
            st, body, _ = _http_get(base, "/recommendations?location=loc-pinecrest")
            self.assertEqual(st, 404)
            self.assertEqual(body["error"]["code"], "FORECAST_UNAVAILABLE")

            # Unknown route
            st, body, _ = _http_get(base, "/nope")
            self.assertEqual(st, 404)
            self.assertEqual(body["error"]["code"], "NOT_FOUND")

            # Method not allowed returns structured JSON 405
            st, body, _ = _http_get(base, "/stations", method="POST")
            self.assertEqual(st, 405)
            self.assertEqual(body["error"]["code"], "METHOD_NOT_ALLOWED")

            # Invalid inputs return structured JSON 400
            st, body, _ = _http_get(base, "/stations?lat=999&lon=80")
            self.assertEqual(st, 400)
            self.assertEqual(body["error"]["code"], "INVALID_LOCATION")

            st, body, _ = _http_get(base, "/recommendations?locationId=loc-northridge&hours=abc")
            self.assertEqual(st, 400)
            self.assertEqual(body["error"]["code"], "INVALID_LOCATION")

            st, body, _ = _http_get(base, "/air-quality")
            self.assertEqual(st, 400)
            self.assertEqual(body["error"]["code"], "INVALID_LOCATION")

            st, body, _ = _http_get(base, "/recommendations")
            self.assertEqual(st, 400)
            self.assertEqual(body["error"]["code"], "INVALID_LOCATION")

            # Unknown location returns honest 404
            st, body, _ = _http_get(base, "/stations?locationId=loc-unknown")
            self.assertEqual(st, 404)
            self.assertEqual(body["error"]["code"], "DATA_NOT_AVAILABLE")

            # Seeded demo mode must honestly set isDemoData=True and non-AWS source label
            st, aq_body, _ = _http_get(base, "/air-quality?locationId=loc-northridge")
            self.assertEqual(st, 200)
            self.assertTrue(aq_body["observation"]["isDemoData"])
            self.assertIn("Demo Fixtures", aq_body["observation"]["source"])

            # Bare GET /stations (exact request sent by AirMapPage & NearbyLocationsPage) must return 200!
            st, bare_stations, _ = _http_get(base, "/stations")
            self.assertEqual(st, 200)
            self.assertEqual(len(bare_stations["stations"]), 5)
            self.assertTrue(all(s["isDemoData"] for s in bare_stations["stations"]))

            # CORS preflight allows POST for /assistant
            st, _, opt_headers = _http_get(base, "/assistant", method="OPTIONS")
            self.assertEqual(st, 200)
            self.assertIn("POST", opt_headers.get("Access-Control-Allow-Methods", ""))

            # POST /assistant handles all 4 quick prompts using real backend records
            for prompt in (
                "When is the better time to go jogging?",
                "How is the air quality near my location?",
                "Compare the next six hours.",
                "Is tomorrow morning relatively better than today evening?",
            ):
                with self.subTest(prompt=prompt):
                    st, a_resp, _ = _http_get(
                        base,
                        "/assistant",
                        method="POST",
                        body={
                            "question": prompt,
                            "locationId": "loc-northridge",
                            "activity": "jogging",
                            "preference": "sensitive_groups",
                            "durationHours": 2,
                        },
                    )
                    self.assertEqual(st, 200)
                    self.assertTrue(a_resp["success"])
                    self.assertIn("Local Demo Data", a_resp["answer"])
                    if "jogging" in prompt:
                        self.assertIn("2-hour jogging", a_resp["answer"])
                        self.assertIn("Sensitive-group weighting", a_resp["answer"])

            # POST /assistant on unavailable forecast explains unavailability honestly
            st, unavail, _ = _http_get(
                base,
                "/assistant",
                method="POST",
                body={
                    "question": "When is the better time to go jogging?",
                    "locationId": "loc-pinecrest",
                    "activity": "jogging",
                    "durationHours": 2,
                },
            )
            self.assertEqual(st, 200)
            self.assertIn("Insufficient forecast data", unavail["answer"])
        finally:
            server.shutdown()
            server.server_close()
            ctx.close()


if __name__ == "__main__":
    unittest.main()
