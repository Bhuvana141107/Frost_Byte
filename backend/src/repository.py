"""Repository layer for AirQualityReadings and AirQualityForecasts.

Supports:
1. DynamoDBRepository (via boto3) for AWS integration with Member 4's tables.
2. MockFixturesRepository for local development and testing without AWS credentials.
"""

from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .analyzer import format_utc_timestamp, normalize_numeric, parse_utc_timestamp


DEFAULT_FIXTURES_PATH = Path(__file__).resolve().parent.parent / "fixtures" / "sample_data.json"


def normalize_station_record(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a station reading into the shared internal repository schema.

    Ensures MockFixturesRepository and DynamoDBRepository emit identical field
    names, numeric types (converting DynamoDB Decimal), and UTC ISO 8601 timestamps.
    """
    parsed_ts = parse_utc_timestamp(raw.get("timestamp"))
    station_id = str(raw.get("station_id") or "").strip()
    location = raw.get("location")
    station_name = raw.get("station_name")

    return {
        "station_id": station_id,
        "station_name": str(station_name).strip() if station_name is not None else None,
        "location": str(location).strip() if location is not None else None,
        "lat": normalize_numeric(raw.get("lat")),
        "lon": normalize_numeric(raw.get("lon")),
        "aqi": normalize_numeric(raw.get("aqi")),
        "pm25": normalize_numeric(raw.get("pm25")),
        "pm10": normalize_numeric(raw.get("pm10")),
        "timestamp": format_utc_timestamp(parsed_ts),
    }


def normalize_forecast_record(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a forecast item into the shared internal repository schema."""
    forecast_dt = parse_utc_timestamp(raw.get("forecast_time"))
    updated_dt = parse_utc_timestamp(raw.get("updated_at"))
    location_id = raw.get("location_id")

    return {
        "location_id": str(location_id).strip() if location_id is not None else "",
        "forecast_time": format_utc_timestamp(forecast_dt),
        "predicted_aqi": normalize_numeric(raw.get("predicted_aqi")),
        "pm25": normalize_numeric(raw.get("pm25")),
        "pm10": normalize_numeric(raw.get("pm10")),
        "updated_at": format_utc_timestamp(updated_dt),
    }


class RepositoryError(Exception):
    """Raised when querying the underlying data store fails."""


class AirQualityRepository(ABC):
    """Abstract data-access contract for readings and forecasts."""

    @abstractmethod
    def get_stations_with_latest_readings(
        self, location: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Return latest observed reading per monitoring station."""

    @abstractmethod
    def get_forecasts_for_location(self, location_id: str) -> List[Dict[str, Any]]:
        """Return hourly forecast records for a given location."""


class DynamoDBRepository(AirQualityRepository):
    """Amazon DynamoDB repository using boto3.

    Table schemas align with API_CONTRACT.md Section 7:
    - AirQualityReadings: PK station_id, SK timestamp
    - AirQualityForecasts: PK location_id, SK forecast_time
    """

    def __init__(
        self,
        region_name: str,
        readings_table_name: str,
        forecasts_table_name: str,
        dynamodb_resource: Any = None,
    ) -> None:
        self.region_name = region_name
        self.readings_table_name = readings_table_name
        self.forecasts_table_name = forecasts_table_name
        self._dynamodb = dynamodb_resource

    def _get_resource(self) -> Any:
        if self._dynamodb is None:
            try:
                import boto3  # type: ignore
            except ImportError as exc:
                raise RepositoryError(
                    "boto3 is required when DATA_BACKEND=dynamodb."
                ) from exc
            self._dynamodb = boto3.resource("dynamodb", region_name=self.region_name)
        return self._dynamodb

    def get_stations_with_latest_readings(
        self, location: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Fetch latest observed reading per station from AirQualityReadings.

        Note: Scanning AirQualityReadings and reducing to the latest timestamp
        per station_id works with the base PK=station_id, SK=timestamp schema
        defined in API_CONTRACT.md without requiring a separate GSI. Once Member 4
        finalizes indexes (e.g., LocationIndex), this can be upgraded to a Query.
        """
        try:
            resource = self._get_resource()
            table = resource.Table(self.readings_table_name)
            items = self._scan_all(table)
        except RepositoryError:
            raise
        except Exception as exc:
            raise RepositoryError(f"Failed to read {self.readings_table_name}: {exc}") from exc

        if location:
            target = location.strip().lower()
            items = [
                item
                for item in items
                if str(item.get("location") or "").strip().lower() == target
            ]

        # Keep only the latest observation per station_id.
        latest_by_station: Dict[str, Dict[str, Any]] = {}
        for item in items:
            sid = str(item.get("station_id") or "").strip()
            if not sid:
                continue
            item_dt = parse_utc_timestamp(item.get("timestamp"))
            existing = latest_by_station.get(sid)
            if existing is None:
                latest_by_station[sid] = item
                continue
            existing_dt = parse_utc_timestamp(existing.get("timestamp"))
            if item_dt is not None and (existing_dt is None or item_dt > existing_dt):
                latest_by_station[sid] = item

        return [normalize_station_record(item) for item in latest_by_station.values()]

    def _build_location_key_condition(self, location_id: str) -> Any:
        """Build DynamoDB KeyConditionExpression for PK=location_id."""
        try:
            from boto3.dynamodb.conditions import Key  # type: ignore

            return Key("location_id").eq(location_id)
        except ImportError as exc:
            # Allow unit tests with an injected fake DynamoDB resource to run locally
            # even when boto3 is not installed; production mode always requires boto3.
            if self._dynamodb is not None:
                return {"Key": "location_id", "Eq": location_id}
            raise RepositoryError(
                "boto3 is required when DATA_BACKEND=dynamodb."
            ) from exc

    def _scan_all(self, table: Any) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        scan_kwargs: Dict[str, Any] = {}
        while True:
            response = table.scan(**scan_kwargs)
            items.extend(response.get("Items", []))
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break
            scan_kwargs["ExclusiveStartKey"] = last_key
        return items

    def get_forecasts_for_location(self, location_id: str) -> List[Dict[str, Any]]:
        """Query AirQualityForecasts by partition key location_id."""
        clean_location = location_id.strip()
        if not clean_location:
            return []

        try:
            resource = self._get_resource()
            table = resource.Table(self.forecasts_table_name)
            key_expr = self._build_location_key_condition(clean_location)

            items: List[Dict[str, Any]] = []
            query_kwargs: Dict[str, Any] = {"KeyConditionExpression": key_expr}
            while True:
                response = table.query(**query_kwargs)
                items.extend(response.get("Items", []))
                last_key = response.get("LastEvaluatedKey")
                if not last_key:
                    break
                query_kwargs["ExclusiveStartKey"] = last_key

            # Fallback case-insensitive match if caller passes "ground a" vs "Ground A"
            if not items:
                target = clean_location.lower()
                items = [
                    it
                    for it in self._scan_all(table)
                    if str(it.get("location_id") or "").strip().lower() == target
                ]
            return [normalize_forecast_record(item) for item in items]
        except RepositoryError:
            raise
        except Exception as exc:
            raise RepositoryError(f"Failed to query {self.forecasts_table_name}: {exc}") from exc


class MockFixturesRepository(AirQualityRepository):
    """In-memory / JSON fixture repository for offline local development and tests.

    Note: Fixture records represent sample test data only — never live readings.
    """

    def __init__(
        self,
        stations: Optional[List[Dict[str, Any]]] = None,
        forecasts: Optional[List[Dict[str, Any]]] = None,
        fixtures_path: Optional[Path] = None,
        reference_time: Optional[datetime] = None,
    ) -> None:
        self._reference_time = (reference_time or datetime.now(timezone.utc)).astimezone(
            timezone.utc
        )
        if stations is not None or forecasts is not None:
            self._stations = [normalize_station_record(s) for s in (stations or [])]
            self._forecasts = [normalize_forecast_record(f) for f in (forecasts or [])]
        else:
            path = fixtures_path or DEFAULT_FIXTURES_PATH
            self._stations, self._forecasts = self._load_fixtures(path)

    def _resolve_station_fixture(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        item = dict(raw)
        if "timestamp" not in item and "relative_minutes_ago" in item:
            offset = item.pop("relative_minutes_ago")
            if offset is not None:
                ts = self._reference_time - timedelta(minutes=int(offset))
                item["timestamp"] = format_utc_timestamp(ts)
            else:
                item["timestamp"] = None
        return item

    def _resolve_forecast_fixture(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        item = dict(raw)
        base_hour = self._reference_time.replace(minute=0, second=0, microsecond=0)
        if "forecast_time" not in item and "relative_hours_ahead" in item:
            hours_ahead = int(item.pop("relative_hours_ahead"))
            item["forecast_time"] = format_utc_timestamp(
                base_hour + timedelta(hours=hours_ahead)
            )
        if "updated_at" not in item and "updated_minutes_ago" in item:
            upd_min = int(item.pop("updated_minutes_ago"))
            item["updated_at"] = format_utc_timestamp(
                self._reference_time - timedelta(minutes=upd_min)
            )
        return item

    def _load_fixtures(self, path: Path) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        if not path.exists():
            return [], []
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        stations = [
            normalize_station_record(self._resolve_station_fixture(s))
            for s in data.get("stations", [])
        ]
        forecasts = [
            normalize_forecast_record(self._resolve_forecast_fixture(f))
            for f in data.get("forecasts", [])
        ]
        return stations, forecasts

    def get_stations_with_latest_readings(
        self, location: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        if not location:
            return list(self._stations)
        target = location.strip().lower()
        return [
            s
            for s in self._stations
            if str(s.get("location") or "").strip().lower() == target
        ]

    def get_forecasts_for_location(self, location_id: str) -> List[Dict[str, Any]]:
        target = location_id.strip().lower()
        return [
            f
            for f in self._forecasts
            if str(f.get("location_id") or "").strip().lower() == target
        ]
