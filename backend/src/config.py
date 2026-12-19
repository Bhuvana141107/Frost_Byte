"""Environment-based configuration for CLEAR AIR WINDOW backend.

All AWS settings come from environment variables so no credentials or
environment-specific values are hardcoded.
"""

from dataclasses import dataclass
import os


def _get_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from environment variables."""

    aws_region: str
    readings_table: str
    forecasts_table: str
    data_backend: str
    fresh_max_minutes: int
    delayed_max_minutes: int
    recommendation_min_hours: int
    recommendation_max_hours: int
    forecast_stale_hours: int
    local_host: str
    local_port: int
    cors_allow_origin: str


def load_settings() -> Settings:
    """Load runtime configuration from environment variables."""
    # Default to DynamoDB when running inside AWS Lambda; default to mock fixtures locally.
    default_backend = "dynamodb" if os.getenv("AWS_LAMBDA_FUNCTION_NAME") else "mock"
    data_backend = os.getenv("DATA_BACKEND", default_backend).strip().lower()
    if data_backend not in ("mock", "dynamodb"):
        data_backend = default_backend

    return Settings(
        aws_region=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "ap-south-1")),
        readings_table=os.getenv("DYNAMODB_READINGS_TABLE", "AirQualityReadings"),
        forecasts_table=os.getenv("DYNAMODB_FORECASTS_TABLE", "AirQualityForecasts"),
        data_backend=data_backend,
        fresh_max_minutes=_get_int_env("FRESH_MAX_MINUTES", 30),
        delayed_max_minutes=_get_int_env("DELAYED_MAX_MINUTES", 120),
        recommendation_min_hours=_get_int_env("RECOMMENDATION_MIN_HOURS", 6),
        recommendation_max_hours=_get_int_env("RECOMMENDATION_MAX_HOURS", 12),
        forecast_stale_hours=_get_int_env("FORECAST_STALE_HOURS", 6),
        local_host=os.getenv("LOCAL_HOST", "localhost"),
        local_port=_get_int_env("LOCAL_PORT", 8000),
        cors_allow_origin=os.getenv("CORS_ALLOW_ORIGIN", "*"),
    )
