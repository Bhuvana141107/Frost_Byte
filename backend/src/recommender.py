"""Clear Air Window recommendation engine based on hourly forecast data.

Follows API_CONTRACT.md Common Data Rules:
- Uses forecast data only (never observed readings).
- Never fabricates missing forecast values.
- Never describes a recommended window as guaranteed safe.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from .analyzer import (
    MAX_CLOCK_SKEW_MINUTES,
    format_utc_timestamp,
    normalize_numeric,
    parse_utc_timestamp,
)


class ForecastUnavailableError(Exception):
    """Raised when forecast data is missing, stale, or insufficient."""


@dataclass(frozen=True)
class ForecastPoint:
    """Single parsed hourly forecast slot."""

    forecast_dt: datetime
    predicted_aqi: Optional[float]
    updated_at: Optional[datetime]


@dataclass(frozen=True)
class RecommendationResult:
    """Computed Clear Air Window recommendation."""

    start: str
    end: str
    forecast_aqi: Optional[float]
    assessment: str
    reason: str
    forecast_updated_at: str


def _parse_forecast_points(raw_forecasts: List[Dict[str, Any]]) -> List[ForecastPoint]:
    """Parse and deduplicate hourly forecast records sorted chronologically."""
    by_hour: Dict[datetime, ForecastPoint] = {}

    for item in raw_forecasts:
        # Ignore observed-only records; never substitute observed AQI for forecasts.
        if item.get("record_type") == "observation":
            continue
        if "predicted_aqi" not in item or "forecast_time" not in item:
            continue

        forecast_dt = parse_utc_timestamp(item.get("forecast_time"))
        if forecast_dt is None:
            continue

        predicted_aqi = normalize_numeric(item.get("predicted_aqi"))
        updated_at = parse_utc_timestamp(item.get("updated_at"))

        # Normalize to hour boundary for contiguous window checking.
        hour_dt = forecast_dt.replace(minute=0, second=0, microsecond=0)
        existing = by_hour.get(hour_dt)

        # Prefer the newer updated_at record even if predicted_aqi is now None
        # (a newer update may explicitly clear an invalidated hour).
        if existing is None:
            by_hour[hour_dt] = ForecastPoint(
                forecast_dt=hour_dt,
                predicted_aqi=predicted_aqi,
                updated_at=updated_at,
            )
        else:
            existing_upd = existing.updated_at or datetime.min.replace(tzinfo=timezone.utc)
            new_upd = updated_at or datetime.min.replace(tzinfo=timezone.utc)
            if new_upd > existing_upd or (
                new_upd == existing_upd
                and existing.predicted_aqi is None
                and predicted_aqi is not None
            ):
                by_hour[hour_dt] = ForecastPoint(
                    forecast_dt=hour_dt,
                    predicted_aqi=predicted_aqi,
                    updated_at=updated_at,
                )

    return sorted(by_hour.values(), key=lambda p: p.forecast_dt)


def _format_hhmm(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%H:%M")


def _filter_fresh_forecasts(
    points: List[ForecastPoint],
    now_utc: datetime,
    forecast_stale_hours: int,
) -> tuple[List[ForecastPoint], datetime]:
    """Validate updated_at timestamps and exclude stale forecast records.

    Rejects future updated_at timestamps beyond clock-skew tolerance and prevents
    a single recently updated forecast point from masking stale sibling records.
    """
    fresh_points: List[ForecastPoint] = []
    for point in points:
        if point.updated_at is None:
            continue

        skew_minutes = (point.updated_at - now_utc).total_seconds() / 60.0
        if skew_minutes > MAX_CLOCK_SKEW_MINUTES:
            raise ForecastUnavailableError(
                "Forecast update timestamp is in the future and cannot be trusted."
            )

        age_hours = (now_utc - point.updated_at).total_seconds() / 3600.0
        if age_hours <= forecast_stale_hours:
            fresh_points.append(point)

    if not fresh_points:
        raise ForecastUnavailableError(
            "Available forecast data is stale or missing update timestamps."
        )

    latest_update = max(p.updated_at for p in fresh_points if p.updated_at is not None)
    return fresh_points, latest_update


def recommend_clear_air_window(
    raw_forecasts: List[Dict[str, Any]],
    reference_time: Optional[datetime] = None,
    min_horizon_hours: int = 6,
    horizon_hours: int = 12,
    min_valid_hours: Optional[int] = None,
    window_hours: int = 1,
    forecast_stale_hours: int = 6,
    min_current_hour_remaining_minutes: int = 30,
) -> RecommendationResult:
    """Analyze hourly forecasts for the next 6-12 hours and identify a better window.

    Args:
        raw_forecasts: Hourly forecast records from AirQualityForecasts.
        reference_time: UTC reference time (defaults to current UTC time).
        min_horizon_hours: Minimum configured lookahead horizon (e.g. 6 hours).
        horizon_hours: Maximum lookahead window in hours (e.g. 12 hours).
        min_valid_hours: Minimum non-null fresh hourly forecasts required;
            defaults to max(3, min_horizon_hours // 2).
        window_hours: Duration of continuous recommended window (default 1 hour).
        forecast_stale_hours: Maximum acceptable age of forecast retrieval.
        min_current_hour_remaining_minutes: Skip the current hour when fewer than
            this many minutes remain in it.

    Raises:
        ForecastUnavailableError: If forecasts are missing, stale, or insufficient.
    """
    if not raw_forecasts:
        raise ForecastUnavailableError("No forecast data is available for this location.")

    if window_hours < 1 or window_hours > 3:
        window_hours = 1

    effective_min_horizon = max(1, min_horizon_hours)
    effective_max_horizon = max(effective_min_horizon, horizon_hours)
    required_valid_hours = (
        min_valid_hours
        if min_valid_hours is not None
        else max(3, effective_min_horizon // 2)
    )

    now_utc = (reference_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
    current_hour = now_utc.replace(minute=0, second=0, microsecond=0)
    remaining_in_current_hour = 60 - now_utc.minute - (now_utc.second / 60.0)
    earliest_hour = (
        current_hour
        if remaining_in_current_hour >= min_current_hour_remaining_minutes
        else current_hour + timedelta(hours=1)
    )
    # Every recommended slot [start, end] must finish at or before horizon_end.
    horizon_end = current_hour + timedelta(hours=effective_max_horizon)

    all_points = _parse_forecast_points(raw_forecasts)
    if not all_points:
        raise ForecastUnavailableError("No valid hourly forecast entries were found.")

    horizon_points = [
        p for p in all_points if earliest_hour <= p.forecast_dt < horizon_end
    ]

    valid_points = [p for p in horizon_points if p.predicted_aqi is not None]
    if not valid_points:
        raise ForecastUnavailableError(
            "Insufficient hourly forecast data in the upcoming forecast horizon."
        )

    fresh_valid_points, latest_updated_at = _filter_fresh_forecasts(
        valid_points, now_utc=now_utc, forecast_stale_hours=forecast_stale_hours
    )
    if len(fresh_valid_points) < max(required_valid_hours, window_hours):
        raise ForecastUnavailableError(
            f"Insufficient fresh hourly forecast data in the next "
            f"{effective_min_horizon} to {effective_max_horizon} hours."
        )

    # Build all valid continuous windows of length `window_hours` within horizon_end.
    candidate_windows: List[Dict[str, Any]] = []
    valid_by_dt = {p.forecast_dt: p for p in fresh_valid_points}

    for point in fresh_valid_points:
        slots: List[ForecastPoint] = []
        is_continuous = True
        for offset in range(window_hours):
            slot_dt = point.forecast_dt + timedelta(hours=offset)
            slot = valid_by_dt.get(slot_dt)
            if slot is None or slot.predicted_aqi is None:
                is_continuous = False
                break
            slots.append(slot)

        if not is_continuous:
            continue

        end_dt = slots[-1].forecast_dt + timedelta(hours=1)
        if end_dt > horizon_end:
            continue

        avg_aqi = sum(float(s.predicted_aqi) for s in slots) / len(slots)
        candidate_windows.append(
            {
                "start_dt": slots[0].forecast_dt,
                "end_dt": end_dt,
                "avg_aqi": avg_aqi,
                "slots": slots,
            }
        )

    if not candidate_windows:
        raise ForecastUnavailableError(
            "No continuous forecast window with valid AQI predictions is available."
        )

    # Choose the window with lowest predicted AQI; break ties by earliest start time.
    best = min(candidate_windows, key=lambda w: (w["avg_aqi"], w["start_dt"]))

    best_aqi_raw = best["avg_aqi"]
    best_aqi: float = round(best_aqi_raw, 1)
    if best_aqi.is_integer():
        best_aqi = int(best_aqi)

    # Compare best window against surrounding forecast hours (outside the chosen window).
    chosen_dts = {s.forecast_dt for s in best["slots"]}
    surrounding_aqis = [
        float(p.predicted_aqi)
        for p in fresh_valid_points
        if p.forecast_dt not in chosen_dts and p.predicted_aqi is not None
    ]

    if surrounding_aqis:
        surrounding_avg = sum(surrounding_aqis) / len(surrounding_aqis)
        diff = surrounding_avg - best["avg_aqi"]
        if diff >= 10:
            assessment = "Relatively better"
            reason = (
                f"Predicted pollution levels (AQI ~{best_aqi}) are lower than "
                f"surrounding forecast hours (avg AQI ~{round(surrounding_avg)}). "
                "Indicates relatively better conditions, not guaranteed safe air quality."
            )
        elif diff > 0:
            assessment = "Slightly better"
            reason = (
                f"Predicted AQI (~{best_aqi}) is slightly lower than surrounding "
                f"forecast hours (avg AQI ~{round(surrounding_avg)}). "
                "Indicates relatively better conditions, not guaranteed safe air quality."
            )
        else:
            assessment = "Similar across window"
            reason = (
                f"Predicted pollution levels (~{best_aqi} AQI) show minimal variation "
                "across the upcoming forecast horizon. Indicates a relative choice, "
                "not guaranteed safe air quality."
            )
    else:
        assessment = "Relatively better"
        reason = (
            "Selected the lowest predicted AQI interval from available forecast hours. "
            "Indicates relatively better conditions, not guaranteed safe air quality."
        )

    formatted_updated_at = format_utc_timestamp(latest_updated_at)
    if formatted_updated_at is None:
        raise ForecastUnavailableError("Forecast update timestamp could not be formatted.")

    return RecommendationResult(
        start=_format_hhmm(best["start_dt"]),
        end=_format_hhmm(best["end_dt"]),
        forecast_aqi=best_aqi,
        assessment=assessment,
        reason=reason,
        forecast_updated_at=formatted_updated_at,
    )
