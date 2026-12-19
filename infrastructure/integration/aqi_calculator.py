"""Documented US EPA PM2.5 (2024) and PM10 AQI estimator for CLEAR AIR WINDOW.

Reference standard:
- U.S. EPA Technical Assistance Document for the Reporting of Daily Air Quality
  (AQI), 40 CFR Part 58 Appendix G, incorporating the 2024 PM2.5 NAAQS update.

IMPORTANT SCIENTIFIC LIMITATIONS:
1. Official EPA AQI values use 24-hour averaged concentrations (or NowCast
   weighted rolling averages). Applying these breakpoints to single-hour
   OpenAQ / Open-Meteo PM concentrations produces an *ESTIMATE*, not an
   official regulatory AQI reading.
2. This helper NEVER overwrites an upstream-provided `aqi` or `predicted_aqi`
   value and returns `None` when both PM2.5 and PM10 are missing or invalid.
3. Callers must clearly distinguish estimated values using the returned
   provenance string (`"estimated_from_pm_us_epa"`).
"""

from __future__ import annotations

from decimal import Decimal
import math
from typing import Any, Dict, List, Optional, Tuple

# (C_low, C_high, I_low, I_high)
PM25_BREAKPOINTS_2024: Tuple[Tuple[float, float, int, int], ...] = (
    (0.0, 9.0, 0, 50),
    (9.1, 35.4, 51, 100),
    (35.5, 55.4, 101, 150),
    (55.5, 125.4, 151, 200),
    (125.5, 225.4, 201, 300),
    (225.5, 325.4, 301, 500),
)

PM10_BREAKPOINTS: Tuple[Tuple[float, float, int, int], ...] = (
    (0.0, 54.0, 0, 50),
    (55.0, 154.0, 51, 100),
    (155.0, 254.0, 101, 150),
    (255.0, 354.0, 151, 200),
    (355.0, 424.0, 201, 300),
    (425.0, 604.0, 301, 500),
)

LIMITATION_NOTE = (
    "Estimated from single-hour PM2.5/PM10 using US EPA (2024) 24-hour breakpoints; "
    "not an official NowCast or regulatory AQI measurement."
)


def _to_valid_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        if value.is_nan() or value.is_infinite():
            return None
        num = float(value)
    elif isinstance(value, (int, float)):
        num = float(value)
    else:
        return None
    if math.isnan(num) or math.isinf(num) or num < 0.0:
        return None
    return num


def _interpolate(
    concentration: float,
    breakpoints: Tuple[Tuple[float, float, int, int], ...],
) -> int:
    for c_low, c_high, i_low, i_high in breakpoints:
        if c_low <= concentration <= c_high:
            return round(((i_high - i_low) / (c_high - c_low)) * (concentration - c_low) + i_low)
    # Above maximum EPA breakpoint — cap at 500
    return 500


def calculate_pm25_subindex(pm25: Any) -> Optional[int]:
    """Compute US EPA (2024) PM2.5 AQI sub-index (concentration truncated to 0.1 ug/m3)."""
    val = _to_valid_float(pm25)
    if val is None:
        return None
    truncated = math.floor(val * 10.0) / 10.0
    return _interpolate(truncated, PM25_BREAKPOINTS_2024)


def calculate_pm10_subindex(pm10: Any) -> Optional[int]:
    """Compute US EPA PM10 AQI sub-index (concentration truncated to integer ug/m3)."""
    val = _to_valid_float(pm10)
    if val is None:
        return None
    truncated = float(math.floor(val))
    return _interpolate(truncated, PM10_BREAKPOINTS)


def estimate_aqi_from_pm(pm25: Any, pm10: Any) -> Tuple[Optional[int], str]:
    """Estimate AQI as max(PM2.5 sub-index, PM10 sub-index), preserving None if unavailable."""
    subindices = [
        idx
        for idx in (calculate_pm25_subindex(pm25), calculate_pm10_subindex(pm10))
        if idx is not None
    ]
    if not subindices:
        return None, "unavailable"
    return max(subindices), "estimated_from_pm_us_epa"


def enrich_observation_with_aqi(record: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    """Return copy of observation with estimated `aqi` only if upstream `aqi` is None."""
    out = dict(record)
    if out.get("aqi") is not None:
        return out, "upstream_observed"
    estimated, source = estimate_aqi_from_pm(out.get("pm25"), out.get("pm10"))
    out["aqi"] = estimated
    return out, source


def enrich_forecast_with_aqi(record: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    """Return copy of forecast with estimated `predicted_aqi` only if upstream value is None."""
    out = dict(record)
    if out.get("predicted_aqi") is not None:
        return out, "upstream_forecast"
    estimated, source = estimate_aqi_from_pm(out.get("pm25"), out.get("pm10"))
    out["predicted_aqi"] = estimated
    return out, source


def enrich_forecasts_batch(records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], bool]:
    """Enrich missing predicted_aqi entries; returns (records, any_estimated)."""
    enriched: List[Dict[str, Any]] = []
    any_estimated = False
    for rec in records:
        updated, src = enrich_forecast_with_aqi(rec)
        if src == "estimated_from_pm_us_epa":
            any_estimated = True
        enriched.append(updated)
    return enriched, any_estimated


__all__ = [
    "LIMITATION_NOTE",
    "PM10_BREAKPOINTS",
    "PM25_BREAKPOINTS_2024",
    "calculate_pm10_subindex",
    "calculate_pm25_subindex",
    "enrich_forecast_with_aqi",
    "enrich_forecasts_batch",
    "enrich_observation_with_aqi",
    "estimate_aqi_from_pm",
]
