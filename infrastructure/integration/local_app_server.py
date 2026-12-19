"""Runnable local HTTP server integrating Members 1, 2, 3, and 4 on localhost:8000.

Connects:
- Member 2 schemas/validation (origin/data-collection, loaded read-only)
- Member 4 DynamoDBWriter, CollectorStorageAdapter, ApiReadAdapter, StructuredJsonLogger,
  and unified_gateway.py format translators
- Member 3 unmodified lambda_handler (origin/recommendation-engine, loaded read-only)
- Member 1 frontend (camelCase endpoints: /air-quality, /stations, /recommendations)

IMPORTANT:
- Local development server only — uses an in-memory typed AttributeValue store.
- Does NOT touch live AWS or claim real OpenAQ/Open-Meteo data.
- Default `--empty` starts with empty tables (returns 404 DATA_NOT_AVAILABLE /
  FORECAST_UNAVAILABLE). Pass `--seed-demo` to load clearly labeled LOCAL DEMO
  records for testing the UI end-to-end.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from infrastructure.cloudwatch.logger import StructuredJsonLogger
from infrastructure.dynamodb.client import DynamoDBWriter
from infrastructure.dynamodb.validators import from_dynamodb_attribute_map
from infrastructure.integration.api_read_adapter import ApiReadAdapter
from infrastructure.integration.aqi_calculator import (
    LIMITATION_NOTE,
    enrich_forecasts_batch,
    enrich_observation_with_aqi,
)
from infrastructure.integration.collector_adapter import CollectorStorageAdapter
from infrastructure.integration.station_registry import load_station_registry
from infrastructure.integration.unified_gateway import (
    _compute_freshness,
    air_quality_record_to_frontend,
    forecasts_to_frontend_recommendations,
    stations_contract_to_frontend,
)


class _LocalSharedStore:
    """In-memory typed DynamoDB store shared by Collector writer and API reader."""

    def __init__(self) -> None:
        self.tables: Dict[str, Dict[Tuple[str, str], Dict[str, Any]]] = {
            "AirQualityReadings": {},
            "AirQualityForecasts": {},
        }

    def put_item(self, **kwargs: Any) -> Dict[str, Any]:
        table_name = kwargs["TableName"]
        item = kwargs["Item"]
        key = (
            (item["station_id"]["S"], item["timestamp"]["S"])
            if table_name == "AirQualityReadings"
            else (item["location_id"]["S"], item["forecast_time"]["S"])
        )
        self.tables[table_name][key] = item
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def batch_write_item(self, **kwargs: Any) -> Dict[str, Any]:
        for table_name, reqs in kwargs["RequestItems"].items():
            for req in reqs:
                self.put_item(TableName=table_name, Item=req["PutRequest"]["Item"])
        return {"UnprocessedItems": {}}

    def Table(self, name: str) -> "_LocalTableView":
        return _LocalTableView(self, name)

    def counts(self) -> Dict[str, int]:
        return {name: len(rows) for name, rows in self.tables.items()}


class _LocalTableView:
    def __init__(self, store: _LocalSharedStore, name: str) -> None:
        self._store = store
        self._name = name

    def _rows(self) -> List[Tuple[Tuple[str, str], Dict[str, Any]]]:
        return [
            (k, from_dynamodb_attribute_map(v))
            for k, v in sorted(self._store.tables[self._name].items())
        ]

    def scan(self, **kwargs: Any) -> Dict[str, Any]:
        return {"Items": [doc for _, doc in self._rows()]}

    def query(self, **kwargs: Any) -> Dict[str, Any]:
        ke = kwargs["KeyConditionExpression"]
        pk = ke["Eq"] if isinstance(ke, dict) else ke.get_expression()["values"][1]
        return {"Items": [doc for (p, _), doc in self._rows() if p == str(pk)]}


def _extract_member3_backend() -> Tuple[tempfile.TemporaryDirectory[str], Dict[str, Any]]:
    """Extract Member 3's unmodified backend from origin/recommendation-engine."""
    tmpdir = tempfile.TemporaryDirectory(prefix="frost_m3_srv_")
    archive = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "archive", "origin/recommendation-engine", "backend"],
        check=True,
        capture_output=True,
    )
    with tarfile.open(fileobj=io.BytesIO(archive.stdout), mode="r:") as tf:
        tf.extractall(path=tmpdir.name, filter="data")
    backend_dir = str(Path(tmpdir.name) / "backend")
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)
    from src.config import Settings
    from src.lambda_handler import handle_request

    settings = Settings(
        aws_region="ap-southeast-2",
        readings_table="AirQualityReadings",
        forecasts_table="AirQualityForecasts",
        data_backend="dynamodb",
        fresh_max_minutes=30,
        delayed_max_minutes=120,
        recommendation_min_hours=6,
        recommendation_max_hours=12,
        forecast_stale_hours=6,
        local_host="localhost",
        local_port=8000,
        cors_allow_origin="*",
    )
    return tmpdir, {"settings": settings, "handle_request": handle_request, "backend_dir": backend_dir}


def _seed_local_demo_data(collector: CollectorStorageAdapter, now: datetime) -> None:
    """Seed clearly labeled LOCAL DEMO records matching the 5 canonical loc-* IDs.

    NOTE: These are synthetic local test records for UI/API verification only —
    NOT real OpenAQ station coordinates or live air-quality measurements.
    """
    iso = lambda dt: dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    base_hour = now.replace(minute=0, second=0, microsecond=0)

    demo_stations = [
        ("loc-northridge", "st-nr-01", "Northridge Valley (Local Demo)", 47.6205, -122.3493, 94, 32.4, 54.1, 10),
        ("loc-harborfront", "st-hf-01", "Harborfront District (Local Demo)", 47.6062, -122.3321, 46, 11.2, 21.8, 15),
        ("loc-cedarwood", "st-cw-01", "Cedarwood Heights (Local Demo)", 47.6588, -122.3032, 38, 8.9, 17.4, 20),
        ("loc-civic", "st-mc-01", "Metro Civic Center (Local Demo)", 47.6101, -122.2015, 118, 42.6, 71.2, 75),
        ("loc-pinecrest", "st-pb-01", "Pinecrest Basin (Local Demo)", 47.5480, -122.3150, None, None, 64.0, 20),
    ]
    obs_records = [
        {
            "station_id": sid,
            "timestamp": iso(now - timedelta(minutes=mins_ago)),
            "location": loc_id,
            "station_name": name,
            "lat": lat,
            "lon": lon,
            "aqi": aqi,
            "pm25": pm25,
            "pm10": pm10,
        }
        for loc_id, sid, name, lat, lon, aqi, pm25, pm10, mins_ago in demo_stations
    ]
    collector.save_observations_batch(obs_records, reference_time=now, request_id="seed-obs")

    forecast_records: List[Dict[str, Any]] = []
    patterns = {
        "loc-northridge": [132, 118, 92, 104, 128, 145, 138, 124, 110, 96, 84, 78],
        "loc-harborfront": [64, 58, 44, 52, 68, 76, 70, 62, 54, 48, 42, 40],
        "loc-cedarwood": [48, 42, 34, 40, 50, 58, 52, 46, 42, 36, 32, 30],
        "loc-civic": [150, 138, 112, 122, 146, 162, 155, 140, 126, 114, 102, 95],
        # Explicitly keep one location with predicted_aqi=None to mirror Open-Meteo behavior
        "loc-pinecrest": [None, None, None, None, None, None],
    }
    for loc_id, aqi_list in patterns.items():
        for offset, pred_aqi in enumerate(aqi_list, start=1):
            forecast_records.append(
                {
                    "location_id": loc_id,
                    "forecast_time": iso(base_hour + timedelta(hours=offset)),
                    "updated_at": iso(now - timedelta(minutes=15)),
                    "predicted_aqi": pred_aqi,
                    "pm25": None if pred_aqi is None else round(pred_aqi * 0.36, 1),
                    "pm10": None if pred_aqi is None else round(pred_aqi * 0.58, 1),
                }
            )
    collector.save_hourly_forecasts(forecast_records, reference_time=now, request_id="seed-fc")


class LocalAppContext:
    """Holds shared store, adapters, logger, and Member 3 backend reference."""

    def __init__(
        self,
        *,
        seed_demo: bool = False,
        estimate_aqi: bool = False,
        stream: Any = None,
    ) -> None:
        self.store = _LocalSharedStore()
        self.seed_demo = seed_demo
        self.estimate_aqi = estimate_aqi
        self.reference_time = datetime.now(timezone.utc) if seed_demo else None
        self.logger = StructuredJsonLogger("clear-air-window-local-gateway", stream=stream)
        writer = DynamoDBWriter("ap-southeast-2", dynamodb_client=self.store, logger=self.logger)
        self.collector = CollectorStorageAdapter(writer=writer, logger=self.logger)
        self.reader = ApiReadAdapter("ap-southeast-2", dynamodb_resource=self.store, logger=self.logger)
        self._m3_tmpdir, self._m3 = _extract_member3_backend()
        if seed_demo:
            _seed_local_demo_data(self.collector, self.reference_time or datetime.now(timezone.utc))

    def close(self) -> None:
        backend_dir = self._m3["backend_dir"]
        if backend_dir in sys.path:
            sys.path.remove(backend_dir)
        self._m3_tmpdir.cleanup()

    def dispatch(self, method: str, path: str, params: Dict[str, str]) -> Tuple[int, Dict[str, Any]]:
        """Route one HTTP GET/OPTIONS request across Member 3 + unified_gateway."""
        if method == "OPTIONS":
            return 200, {"success": True}
        if method != "GET":
            return 405, {
                "success": False,
                "error": {"code": "METHOD_NOT_ALLOWED", "message": f"Method '{method}' not allowed."},
            }

        want_frontend = (
            params.get("format", "").strip().lower() == "frontend"
            or "locationId" in params
            or "latitude" in params
            or "longitude" in params
        )
        location = (params.get("location") or params.get("locationId") or "").strip()
        lat = params.get("lat") or params.get("latitude")
        lon = params.get("lon") or params.get("longitude")
        now_ref = datetime.now(timezone.utc) if self.seed_demo else None
        source_label = (
            "Local In-Memory Store (Demo Fixtures — Not Live AWS)"
            if self.seed_demo
            else "Local In-Memory Store (Empty)"
        )

        if path == "/health":
            return 200, {
                "status": "ok",
                "mode": "local_in_memory",
                "aws_region_target": "ap-southeast-2",
                "aws_deployed": False,
                "seed_demo": self.seed_demo,
                "estimate_aqi_from_pm": self.estimate_aqi,
                "tables": self.store.counts(),
            }

        if path == "/config/stations":
            registry = load_station_registry()
            return 200, registry

        if path == "/air-quality":
            if not location:
                return 400, {
                    "success": False,
                    "error": {"code": "INVALID_LOCATION", "message": "Provide 'location' or 'locationId'."},
                }
            raw_stations = self.reader.get_stations_with_latest_readings(location=location)
            aqi_source = "unavailable"
            if self.estimate_aqi and raw_stations:
                enriched_rows: List[Dict[str, Any]] = []
                for row in raw_stations:
                    upd, src = enrich_observation_with_aqi(row)
                    enriched_rows.append(upd)
                    aqi_source = src
                raw_stations = enriched_rows
            payload = air_quality_record_to_frontend(
                raw_stations,
                location_id=location,
                station_id=params.get("stationId") or params.get("station_id"),
                reference_time=now_ref,
                aqi_source=aqi_source if self.estimate_aqi else None,
                source_label=source_label,
                is_demo_data=self.seed_demo,
            )
            if self.estimate_aqi and payload.get("observation") is not None:
                payload["aqiSource"] = aqi_source
                if aqi_source == "estimated_from_pm_us_epa":
                    payload["aqiLimitation"] = LIMITATION_NOTE
            return 200, payload

        # Notice: Member 1 calls GET /stations with NO query params to list all stations.
        # Serve all stations whenever no location/coords filter is given unless format=contract.
        want_contract = params.get("format", "").strip().lower() == "contract"
        if path == "/stations":
            m3_params: Dict[str, str] = {}
            if location:
                m3_params["location"] = location
            if lat is not None and lon is not None:
                m3_params["lat"] = str(lat)
                m3_params["lon"] = str(lon)
            if "max_radius_km" in params:
                m3_params["max_radius_km"] = params["max_radius_km"]

            if not m3_params and not want_contract:
                raw_all = self.reader.get_stations_with_latest_readings()
                if not raw_all:
                    return 404, {
                        "success": False,
                        "error": {"code": "DATA_NOT_AVAILABLE", "message": "No stations available."},
                    }
                synthetic_contract = {
                    "success": True,
                    "location": "all",
                    "stations": [
                        {
                            "station_id": r["station_id"],
                            "station_name": r.get("station_name") or r["station_id"],
                            "aqi": r.get("aqi"),
                            "distance_km": None,
                            "freshness": _compute_freshness(r.get("timestamp"), reference_time=now_ref),
                            "timestamp": r.get("timestamp"),
                        }
                        for r in raw_all
                    ],
                }
                return 200, stations_contract_to_frontend(
                    synthetic_contract,
                    raw_all,
                    source_label=source_label,
                    is_demo_data=self.seed_demo,
                )

            m3_resp = self._m3["handle_request"](
                {"httpMethod": "GET", "path": "/stations", "queryStringParameters": m3_params},
                repository=self.reader,
                settings=self._m3["settings"],
                reference_time=now_ref,
            )
            status = int(m3_resp["statusCode"])
            body = json.loads(m3_resp["body"])
            if want_frontend and status == 200:
                raw_stations = self.reader.get_stations_with_latest_readings(location=location or None)
                return 200, stations_contract_to_frontend(
                    body,
                    raw_stations,
                    source_label=source_label,
                    is_demo_data=self.seed_demo,
                )
            return status, body

        if path == "/recommendations":
            if not location:
                return 400, {
                    "success": False,
                    "error": {"code": "INVALID_LOCATION", "message": "Provide 'location' or 'locationId'."},
                }
            m3_params = {"location": location}
            if "window_hours" in params:
                m3_params["window_hours"] = params["window_hours"]
            hours = 24
            if "hours" in params and params["hours"].strip() != "":
                try:
                    hours = int(params["hours"])
                except ValueError:
                    return 400, {
                        "success": False,
                        "error": {
                            "code": "INVALID_LOCATION",
                            "message": "Invalid 'hours' parameter: must be an integer between 1 and 48.",
                        },
                    }
                if hours < 1 or hours > 48:
                    return 400, {
                        "success": False,
                        "error": {
                            "code": "INVALID_LOCATION",
                            "message": "Invalid 'hours' parameter: must be between 1 and 48.",
                        },
                    }

            raw_fc_for_m3 = self.reader.get_forecasts_for_location(location)
            any_estimated = False
            repo_for_m3 = self.reader
            if self.estimate_aqi and raw_fc_for_m3:
                enriched_fc, any_estimated = enrich_forecasts_batch(raw_fc_for_m3)
                if any_estimated:
                    class _EnrichedForecastRepo:
                        def __init__(self, base, items):
                            self._base = base
                            self._items = items
                        def get_stations_with_latest_readings(self, loc=None):
                            return self._base.get_stations_with_latest_readings(loc)
                        def get_forecasts_for_location(self, loc_id):
                            return self._items
                    repo_for_m3 = _EnrichedForecastRepo(self.reader, enriched_fc)
                    raw_fc_for_m3 = enriched_fc

            m3_resp = self._m3["handle_request"](
                {"httpMethod": "GET", "path": "/recommendations", "queryStringParameters": m3_params},
                repository=repo_for_m3,
                settings=self._m3["settings"],
                reference_time=now_ref,
            )
            status = int(m3_resp["statusCode"])
            body = json.loads(m3_resp["body"])
            if want_frontend:
                if not raw_fc_for_m3:
                    return status, body
                fe_payload = forecasts_to_frontend_recommendations(
                    location,
                    raw_fc_for_m3,
                    contract_recommendation=body if status == 200 else None,
                    hours=hours,
                    is_demo_data=self.seed_demo,
                )
                if any_estimated:
                    fe_payload["aqiSource"] = "estimated_from_pm_us_epa"
                    fe_payload["aqiLimitation"] = LIMITATION_NOTE
                return 200, fe_payload
            if any_estimated and status == 200:
                body["aqi_source"] = "estimated_from_pm_us_epa"
            return status, body

        if path == "/assistant":
            return self._handle_assistant(params, now_ref, source_label)

        return 404, {
            "success": False,
            "error": {"code": "NOT_FOUND", "message": f"Endpoint '{path}' was not found."},
        }

    def _handle_assistant(
        self,
        params: Dict[str, str],
        now_ref: Optional[datetime],
        source_label: str,
    ) -> Tuple[int, Dict[str, Any]]:
        question = (params.get("question") or params.get("q") or "").strip()
        location = (params.get("locationId") or params.get("location") or "").strip()
        activity = (params.get("activity") or "walking").strip().lower().replace("_", " ")
        preference = (params.get("preference") or "general").strip().lower()
        try:
            duration = max(1, min(4, int(params.get("durationHours") or params.get("duration") or 2)))
        except ValueError:
            duration = 2

        if not question:
            return 400, {
                "success": False,
                "error": {"code": "INVALID_REQUEST", "message": "Question text is required."},
            }
        if not location:
            return 400, {
                "success": False,
                "error": {"code": "INVALID_LOCATION", "message": "Provide 'locationId' or 'location'."},
            }

        raw_stations = self.reader.get_stations_with_latest_readings(location=location)
        aqi_src: Optional[str] = None
        if self.estimate_aqi and raw_stations:
            enriched_st: List[Dict[str, Any]] = []
            for row in raw_stations:
                upd, src = enrich_observation_with_aqi(row)
                enriched_st.append(upd)
                aqi_src = src
            raw_stations = enriched_st
        obs = air_quality_record_to_frontend(
            raw_stations,
            location_id=location,
            reference_time=now_ref,
            aqi_source=aqi_src,
            source_label=source_label,
            is_demo_data=self.seed_demo,
        ).get("observation")

        raw_fc = self.reader.get_forecasts_for_location(location)
        fc_estimated = False
        if self.estimate_aqi and raw_fc:
            raw_fc, fc_estimated = enrich_forecasts_batch(raw_fc)
        sorted_fc = sorted(raw_fc, key=lambda f: str(f.get("forecast_time") or ""))

        loc_name = obs["locationName"] if obs else location
        prefix = "[Local Demo Data] " if self.seed_demo else ""
        q = question.lower()

        def _fmt_hhmm(iso_ts: Any) -> str:
            return iso_ts[11:16] if isinstance(iso_ts, str) and len(iso_ts) >= 16 else ""

        valid_fc = [f for f in sorted_fc if f.get("predicted_aqi") is not None]

        # 1. Compare next 6 hours
        if "six hours" in q or "6 hours" in q or ("compare" in q and "morning" not in q and "evening" not in q):
            next_six = [f for f in sorted_fc[:6] if f.get("predicted_aqi") is not None]
            if not next_six:
                answer = (
                    f"{prefix}Hourly forecast AQI data is currently unavailable to compare the next 6 hours "
                    f"for {loc_name}. No values were fabricated."
                )
            else:
                low = min(next_six, key=lambda f: f["predicted_aqi"])
                high = max(next_six, key=lambda f: f["predicted_aqi"])
                avg = round(sum(float(f["predicted_aqi"]) for f in next_six) / len(next_six))
                est_note = " (US EPA 2024 estimate from PM2.5/PM10)" if fc_estimated else ""
                answer = (
                    f"{prefix}Over the next {len(next_six)} available forecast hours in {loc_name}, "
                    f"AQI averages {avg}{est_note}, ranging from {low['predicted_aqi']} around "
                    f"{_fmt_hhmm(low['forecast_time'])} UTC to {high['predicted_aqi']} around "
                    f"{_fmt_hhmm(high['forecast_time'])} UTC. "
                    f"Relatively better hour: {_fmt_hhmm(low['forecast_time'])} UTC."
                )
        # 2. Morning vs evening comparison
        elif "morning" in q or "evening" in q:
            morning_pts = []
            evening_pts = []
            for f in valid_fc:
                ts = str(f.get("forecast_time") or "")
                if len(ts) >= 13 and ts[11:13].isdigit():
                    hr = int(ts[11:13])
                    if 5 <= hr <= 11:
                        morning_pts.append(f)
                    elif 17 <= hr <= 22:
                        evening_pts.append(f)
            if morning_pts and evening_pts:
                m_avg = round(sum(float(f["predicted_aqi"]) for f in morning_pts) / len(morning_pts))
                e_avg = round(sum(float(f["predicted_aqi"]) for f in evening_pts) / len(evening_pts))
                if m_avg < e_avg:
                    verdict = f"Morning forecast hours (avg AQI {m_avg}) look relatively better than evening hours (avg AQI {e_avg})."
                elif e_avg < m_avg:
                    verdict = f"Evening forecast hours (avg AQI {e_avg}) look relatively better than morning hours (avg AQI {m_avg})."
                else:
                    verdict = f"Morning and evening forecast hours look similar (avg AQI {m_avg})."
                answer = (
                    f"{prefix}In {loc_name}, {verdict} Based on {len(morning_pts)} morning and "
                    f"{len(evening_pts)} evening UTC forecast slots. Indicates relative conditions, not guaranteed safe air."
                )
            else:
                answer = (
                    f"{prefix}Not enough morning (05:00–11:59 UTC) and evening (17:00–22:59 UTC) forecast slots "
                    f"are available for {loc_name} yet ({len(morning_pts)} morning, {len(evening_pts)} evening found)."
                )
        # 3. Current air quality near location
        elif "how is" in q or "current" in q or "near my location" in q or "now" in q:
            if not obs:
                answer = f"{prefix}No air-quality reading is currently stored for {loc_name}."
            elif obs["aqi"] is None:
                pm_text = f"PM2.5: {obs['pm25'] if obs['pm25'] is not None else '—'} µg/m³, PM10: {obs['pm10'] if obs['pm10'] is not None else '—'} µg/m³"
                answer = f"{prefix}{loc_name} has no AQI value available yet ({pm_text}). Freshness: {obs['freshness']}. {obs['explanation']}"
            else:
                answer = (
                    f"{prefix}{loc_name} reports AQI {obs['aqi']} (PM2.5: {obs['pm25'] if obs['pm25'] is not None else '—'} µg/m³, "
                    f"PM10: {obs['pm10'] if obs['pm10'] is not None else '—'} µg/m³, freshness: {obs['freshness']}). "
                    f"{obs['explanation']}"
                )
        # 4. Best consecutive window using duration, activity & preference
        else:
            if len(valid_fc) < duration:
                answer = (
                    f"{prefix}Insufficient forecast data to recommend a {duration}-hour {activity} window "
                    f"for {loc_name} ({len(valid_fc)} valid forecast hour(s) available)."
                )
            else:
                candidates = []
                weight = 0.45 if preference == "sensitive_groups" else (0.3 if preference == "lowest_pollution" else 0.15)
                exertion = 0.35 if activity in ("jogging", "cycling", "outdoor sports") else 0.2
                for i in range(len(sorted_fc) - duration + 1):
                    window = sorted_fc[i : i + duration]
                    if any(w.get("predicted_aqi") is None for w in window):
                        continue
                    aqis = [float(w["predicted_aqi"]) for w in window]
                    avg_a = sum(aqis) / len(aqis)
                    peak_a = max(aqis)
                    score = avg_a + peak_a * (weight + exertion)
                    candidates.append((score, round(avg_a), window))
                if not candidates:
                    answer = f"{prefix}No contiguous {duration}-hour forecast window without missing values is available for {loc_name}."
                else:
                    _, best_avg, best_win = min(candidates, key=lambda c: c[0])
                    start_t = _fmt_hhmm(best_win[0]["forecast_time"])
                    end_hr = (int(best_win[-1]["forecast_time"][11:13]) + 1) % 24
                    end_t = f"{end_hr:02d}:00"
                    pref_note = (
                        " Sensitive-group weighting applied to avoid peak spikes."
                        if preference == "sensitive_groups"
                        else (" Lowest-pollution weighting applied." if preference == "lowest_pollution" else "")
                    )
                    answer = (
                        f"{prefix}For a {duration}-hour {activity} session in {loc_name}, the relatively better "
                        f"forecast window is {start_t}–{end_t} UTC (avg AQI ~{best_avg}).{pref_note} "
                        f"Note: relative comparison only, not guaranteed safe outdoor air quality."
                    )

        return 200, {
            "success": True,
            "locationId": location,
            "locationName": loc_name,
            "answer": answer,
            "activity": activity,
            "preference": preference,
            "durationHours": duration,
            "forecastCount": len(valid_fc),
            "isDemoData": self.seed_demo,
            "source": source_label,
        }


def create_server(host: str, port: int, app_ctx: LocalAppContext) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer bound to the given LocalAppContext."""

    class _Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, payload: Dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type,Authorization")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _handle(self, method: str) -> None:
            parsed = urlparse(self.path)
            qs = parse_qs(parsed.query, keep_blank_values=True)
            params = {k: vals[-1] for k, vals in qs.items() if vals}
            if method == "POST" and (parsed.path.rstrip("/") or "/") == "/assistant":
                length = int(self.headers.get("Content-Length") or "0")
                if length > 0:
                    try:
                        body = json.loads(self.rfile.read(length).decode("utf-8"))
                        if isinstance(body, dict):
                            for k, v in body.items():
                                if v is not None:
                                    params[str(k)] = str(v)
                    except (ValueError, UnicodeDecodeError):
                        self._send(400, {
                            "success": False,
                            "error": {"code": "INVALID_JSON", "message": "Request body must be valid JSON."},
                        })
                        return
                status, resp_body = app_ctx.dispatch("GET", "/assistant", params)
                self._send(status, resp_body)
                return
            status, body = app_ctx.dispatch(method, parsed.path.rstrip("/") or "/", params)
            self._send(status, body)

        def do_GET(self) -> None:  # noqa: N802
            self._handle("GET")

        def do_OPTIONS(self) -> None:  # noqa: N802
            self._handle("OPTIONS")

        def do_POST(self) -> None:  # noqa: N802
            self._handle("POST")

        def do_PUT(self) -> None:  # noqa: N802
            self._handle("PUT")

        def do_DELETE(self) -> None:  # noqa: N802
            self._handle("DELETE")

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            app_ctx.logger.log_event("INFO", "http_request", status="ok", detail=format % args)

    return ThreadingHTTPServer((host, port), _Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description="CLEAR AIR WINDOW local unified HTTP server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--seed-demo", action="store_true", help="Load clearly labeled local demo fixtures.")
    mode.add_argument("--empty", action="store_true", help="Start with empty DynamoDB tables (default).")
    parser.add_argument(
        "--estimate-aqi",
        action="store_true",
        help="Opt-in: estimate missing AQI/predicted_aqi from PM2.5/PM10 using US EPA (2024) breakpoints.",
    )
    args = parser.parse_args()

    ctx = LocalAppContext(seed_demo=bool(args.seed_demo), estimate_aqi=bool(args.estimate_aqi))
    server = create_server(args.host, args.port, ctx)
    print(
        f"CLEAR AIR WINDOW local unified server running on http://{args.host}:{args.port} "
        f"(seed_demo={ctx.seed_demo}, estimate_aqi={ctx.estimate_aqi})"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        ctx.close()


if __name__ == "__main__":
    main()
