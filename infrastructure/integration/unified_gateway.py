"""Unified integration adapter translating between API_CONTRACT.md and Member 1 frontend.

Bridges the real schema mismatch discovered across the Frost_Byte team branches:
- Member 3 / API_CONTRACT.md: snake_case JSON, freshness = Fresh|Delayed|Stale|Unknown,
  GET /stations?location=...&lat=...&lon=... and GET /recommendations?location=...
- Member 1 (origin/frontend): camelCase JSON, freshness = recent|aging|stale|unavailable,
  GET /air-quality?locationId=..., GET /stations?locationId=...&latitude=...&longitude=...,
  and GET /recommendations?locationId=...&hours=24

Does NOT fabricate missing readings or AQI values (null stays null).
Does NOT modify Member 1, Member 2, or Member 3 branches or API_CONTRACT.md.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

FRESHNESS_TO_FRONTEND = {
    "Fresh": "recent",
    "Delayed": "aging",
    "Stale": "stale",
    "Unknown": "unavailable",
}


def map_freshness_to_frontend(freshness: Optional[str]) -> str:
    """Map API_CONTRACT.md freshness label to Member 1 DataFreshness union."""
    if not freshness:
        return "unavailable"
    return FRESHNESS_TO_FRONTEND.get(freshness, "unavailable")


def _compute_freshness(timestamp_iso: Optional[str], reference_time: Optional[datetime] = None) -> str:
    if not timestamp_iso or not isinstance(timestamp_iso, str):
        return "Unknown"
    cleaned = timestamp_iso.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return "Unknown"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    now = (reference_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
    age_min = (now - dt).total_seconds() / 60.0
    if age_min < -5:
        return "Unknown"
    if age_min <= 30:
        return "Fresh"
    if age_min <= 120:
        return "Delayed"
    return "Stale"


def stations_contract_to_frontend(
    contract_payload: Dict[str, Any],
    raw_station_records: Optional[List[Dict[str, Any]]] = None,
    *,
    source_label: str = "AWS DynamoDB (AirQualityReadings)",
    is_demo_data: bool = False,
) -> Dict[str, Any]:
    """Convert Member 3 GET /stations payload into Member 1 StationsResponse."""
    raw_by_id = {
        str(rec.get("station_id") or ""): rec
        for rec in (raw_station_records or [])
    }
    stations_out: List[Dict[str, Any]] = []
    locations_seen: Dict[str, Dict[str, Any]] = {}

    for st in contract_payload.get("stations") or []:
        sid = str(st.get("station_id") or "")
        raw = raw_by_id.get(sid, {})
        location_id = str(raw.get("location") or contract_payload.get("location") or "")
        name = str(st.get("station_name") or raw.get("station_name") or sid)
        lat = raw.get("lat")
        lon = raw.get("lon")
        freshness_fe = map_freshness_to_frontend(st.get("freshness"))
        sensor_status = (
            "offline"
            if freshness_fe == "unavailable"
            else ("intermittent" if freshness_fe == "stale" else "operational")
        )

        stations_out.append(
            {
                "stationId": sid,
                "locationId": location_id,
                "name": name,
                "neighborhood": name,
                "city": location_id,
                "latitude": lat,
                "longitude": lon,
                "distanceKm": st.get("distance_km"),
                "aqi": st.get("aqi"),
                "pm25": raw.get("pm25"),
                "pm10": raw.get("pm10"),
                "lastObservedAt": st.get("timestamp"),
                "freshness": freshness_fe,
                "source": source_label,
                "sensorStatus": sensor_status,
                "isDemoData": is_demo_data,
            }
        )
        if location_id and location_id not in locations_seen:
            locations_seen[location_id] = {
                "locationId": location_id,
                "name": name,
                "region": location_id,
                "latitude": lat,
                "longitude": lon,
                "primaryStationId": sid,
            }

    return {
        "stations": stations_out,
        "locations": list(locations_seen.values()),
    }


def air_quality_record_to_frontend(
    raw_station_records: List[Dict[str, Any]],
    *,
    location_id: str,
    station_id: Optional[str] = None,
    reference_time: Optional[datetime] = None,
    aqi_source: Optional[str] = None,
    source_label: str = "AWS DynamoDB (AirQualityReadings)",
    is_demo_data: bool = False,
) -> Dict[str, Any]:
    """Convert latest AirQualityReadings record into Member 1 GET /air-quality payload."""
    candidates = [
        r for r in raw_station_records
        if str(r.get("location") or "").strip().lower() == location_id.strip().lower()
    ]
    if station_id:
        station_matches = [
            r for r in candidates
            if str(r.get("station_id") or "").strip() == station_id.strip()
        ]
        if station_matches:
            candidates = station_matches

    if not candidates:
        return {"observation": None, "historicalTrends": [], "notifications": []}

    latest = max(candidates, key=lambda r: str(r.get("timestamp") or ""))
    freshness = _compute_freshness(latest.get("timestamp"), reference_time=reference_time)
    aqi_val = latest.get("aqi")
    pm25_val = latest.get("pm25")
    pm10_val = latest.get("pm10")

    resolved_source = source_label
    if aqi_source == "estimated_from_pm_us_epa" and aqi_val is not None:
        resolved_source = f"Estimated from PM2.5/PM10 (US EPA 2024 breakpoints) • {source_label}"
        explanation = (
            "AQI is estimated from single-hour PM2.5/PM10 using US EPA (2024) 24-hour "
            "breakpoints — not an official NowCast or regulatory AQI reading."
        )
    elif aqi_val is None and (pm25_val is not None or pm10_val is not None):
        explanation = (
            "Observed PM2.5/PM10 measurements are available; AQI is null because the "
            "upstream OpenAQ collector does not supply a precomputed AQI value."
        )
    elif aqi_val is None:
        explanation = "No AQI measurement is currently available for this station."
    else:
        explanation = (
            "Local demo fixture reading (not live AWS or OpenAQ data)."
            if is_demo_data
            else "Latest observed reading retrieved from Amazon DynamoDB."
        )

    observation = {
        "locationId": str(latest.get("location") or location_id),
        "locationName": str(latest.get("station_name") or latest.get("location") or location_id),
        "stationId": str(latest.get("station_id") or ""),
        "stationName": str(latest.get("station_name") or latest.get("station_id") or ""),
        "aqi": aqi_val,
        "previousAqi": None,
        "pm25": pm25_val,
        "pm10": pm10_val,
        "observedAt": latest.get("timestamp"),
        "freshness": map_freshness_to_frontend(freshness),
        "source": resolved_source,
        "trend": "insufficient_data",
        "explanation": explanation,
        "weather": None,
        "isDemoData": is_demo_data,
    }
    return {"observation": observation, "historicalTrends": [], "notifications": []}


def forecasts_to_frontend_recommendations(
    location_id: str,
    raw_forecasts: List[Dict[str, Any]],
    contract_recommendation: Optional[Dict[str, Any]] = None,
    *,
    location_name: Optional[str] = None,
    hours: int = 24,
    is_demo_data: bool = False,
) -> Dict[str, Any]:
    """Convert AirQualityForecasts (+ optional Member 3 recommendation) to Member 1 payload."""
    sorted_fc = sorted(
        raw_forecasts, key=lambda f: str(f.get("forecast_time") or "")
    )[: max(1, hours)]

    hourly_out: List[Dict[str, Any]] = []
    last_updated: Optional[str] = None
    for fc in sorted_fc:
        ts = fc.get("forecast_time")
        hour_label = ts[11:16] if isinstance(ts, str) and len(ts) >= 16 else ""
        upd = fc.get("updated_at")
        if upd and (last_updated is None or str(upd) > last_updated):
            last_updated = str(upd)
        hourly_out.append(
            {
                "timestamp": ts,
                "hourLabel": hour_label,
                "aqi": fc.get("predicted_aqi"),
                "pm25": fc.get("pm25"),
                "pm10": fc.get("pm10"),
                "isObserved": False,
            }
        )

    payload: Dict[str, Any] = {
        "hourlyForecast": hourly_out,
        "lastForecastUpdate": (
            contract_recommendation.get("forecast_updated_at")
            if contract_recommendation
            else last_updated
        ),
        "locationName": location_name or location_id,
    }
    if contract_recommendation and contract_recommendation.get("success"):
        win = contract_recommendation.get("recommended_window") or {}
        start = str(win.get("start") or "")
        end = str(win.get("end") or "")
        payload["recommendation"] = {
            "locationId": location_id,
            "locationName": location_name or location_id,
            "hasSufficientData": contract_recommendation.get("forecast_aqi") is not None,
            "primaryWindow": {
                "id": f"{location_id}-{start}-{end}",
                "startTime": start,
                "endTime": end,
                "startLabel": start,
                "endLabel": end,
                "expectedAqi": contract_recommendation.get("forecast_aqi"),
                "expectedPm25": None,
                "durationHours": 1,
                "reason": contract_recommendation.get("reason") or "",
                "comparisonNote": contract_recommendation.get("assessment") or "",
            },
            "alternativeWindows": [],
            "lowestPointInterval": (
                {
                    "timeLabel": f"{start}-{end}",
                    "expectedAqi": contract_recommendation.get("forecast_aqi"),
                }
                if contract_recommendation.get("forecast_aqi") is not None
                else None
            ),
            "confidence": "Moderate",
            "confidenceReason": contract_recommendation.get("assessment") or "",
            "dataCompletenessPercent": 100 if hourly_out else 0,
            "availableForecastHours": len(hourly_out),
            "lastForecastUpdate": contract_recommendation.get("forecast_updated_at"),
            "uncertaintyNotice": (
                "Indicates relatively better conditions based on forecast data, "
                "not guaranteed safe outdoor air quality."
            ),
            "isDemoData": is_demo_data,
        }
    return payload


__all__ = [
    "FRESHNESS_TO_FRONTEND",
    "air_quality_record_to_frontend",
    "forecasts_to_frontend_recommendations",
    "map_freshness_to_frontend",
    "stations_contract_to_frontend",
]
