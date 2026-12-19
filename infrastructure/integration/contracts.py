"""Shared API_CONTRACT.md field definitions used by Member 4 integration adapters/tests.

Matches origin/main:API_CONTRACT.md Sections 4, 5, and 7 without modifying it.
Member 3 additionally reads station_name, lat, and lon from AirQualityReadings.
"""

from __future__ import annotations

API_CONTRACT_READINGS_TABLE = "AirQualityReadings"
API_CONTRACT_FORECASTS_TABLE = "AirQualityForecasts"

READINGS_PRIMARY_KEY = ("station_id", "timestamp")
FORECASTS_PRIMARY_KEY = ("location_id", "forecast_time")

READINGS_CONTRACT_FIELDS = frozenset(
    {"station_id", "timestamp", "location", "aqi", "pm25", "pm10"}
)
READINGS_MEMBER3_EXTENSION_FIELDS = frozenset({"station_name", "lat", "lon"})
READINGS_EXPECTED_FIELDS = READINGS_CONTRACT_FIELDS | READINGS_MEMBER3_EXTENSION_FIELDS

FORECASTS_EXPECTED_FIELDS = frozenset(
    {"location_id", "forecast_time", "predicted_aqi", "pm25", "pm10", "updated_at"}
)

STATIONS_ITEM_RESPONSE_FIELDS = frozenset(
    {"station_id", "station_name", "aqi", "distance_km", "freshness", "timestamp"}
)
RECOMMENDATIONS_RESPONSE_FIELDS = frozenset(
    {
        "success",
        "location",
        "recommended_window",
        "forecast_aqi",
        "assessment",
        "reason",
        "forecast_updated_at",
    }
)
API_CONTRACT_ERROR_CODES = frozenset(
    {
        "DATA_NOT_AVAILABLE",
        "INVALID_LOCATION",
        "API_FAILURE",
        "INTERNAL_ERROR",
        "FORECAST_UNAVAILABLE",
    }
)
