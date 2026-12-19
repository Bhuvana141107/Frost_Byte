"""Loader & validator for the configurable canonical station registry (Member 4).

Keeps unverified real-world coordinates and OpenAQ v3 location IDs strictly
nullable (`configured: false`) so no real station data is ever fabricated.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "config" / "stations.template.json"


class StationRegistryError(ValueError):
    """Raised when a station registry file fails validation."""


def _is_valid_coord(val: Any, min_v: float, max_v: float) -> bool:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    return math.isfinite(val) and min_v <= float(val) <= max_v


def validate_station_registry(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Validate canonical station entries; enforce complete data when configured=true."""
    if not isinstance(data, dict) or not isinstance(data.get("locations"), list):
        raise StationRegistryError("Registry JSON must contain a 'locations' list.")

    seen_locs = set()
    seen_stations = set()
    entries: List[Dict[str, Any]] = []

    for idx, entry in enumerate(data["locations"]):
        if not isinstance(entry, dict):
            raise StationRegistryError(f"Entry {idx} must be an object.")
        loc_id = str(entry.get("location_id") or "").strip()
        st_id = str(entry.get("station_id") or "").strip()
        if not loc_id or not st_id:
            raise StationRegistryError(f"Entry {idx} requires non-empty location_id and station_id.")
        if loc_id in seen_locs:
            raise StationRegistryError(f"Duplicate location_id in registry: '{loc_id}'.")
        if st_id in seen_stations:
            raise StationRegistryError(f"Duplicate station_id in registry: '{st_id}'.")
        seen_locs.add(loc_id)
        seen_stations.add(st_id)

        configured = bool(entry.get("configured", False))
        lat = entry.get("lat")
        lon = entry.get("lon")
        openaq_id = entry.get("openaq_location_id")

        if configured:
            if not _is_valid_coord(lat, -90.0, 90.0) or not _is_valid_coord(lon, -180.0, 180.0):
                raise StationRegistryError(
                    f"Configured station '{st_id}' ({loc_id}) requires valid lat/lon coordinates."
                )
            if openaq_id is None or str(openaq_id).strip() == "":
                raise StationRegistryError(
                    f"Configured station '{st_id}' ({loc_id}) requires a verified openaq_location_id."
                )
        else:
            if lat is not None and not _is_valid_coord(lat, -90.0, 90.0):
                raise StationRegistryError(f"Station '{st_id}' has out-of-range lat: {lat!r}")
            if lon is not None and not _is_valid_coord(lon, -180.0, 180.0):
                raise StationRegistryError(f"Station '{st_id}' has out-of-range lon: {lon!r}")

        entries.append(dict(entry))
    return entries


def load_station_registry(path: Path | None = None) -> Dict[str, Any]:
    """Load and validate station registry JSON, returning status summary + entries."""
    target = path or DEFAULT_REGISTRY_PATH
    raw = json.loads(target.read_text(encoding="utf-8"))
    entries = validate_station_registry(raw)
    configured_count = sum(1 for e in entries if e.get("configured"))
    return {
        "registry_path": str(target.name),
        "total_locations": len(entries),
        "configured_count": configured_count,
        "unconfigured_count": len(entries) - configured_count,
        "locations": entries,
    }


__all__ = [
    "DEFAULT_REGISTRY_PATH",
    "StationRegistryError",
    "load_station_registry",
    "validate_station_registry",
]
