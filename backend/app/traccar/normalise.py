"""Normalise raw Traccar JSON into internal, unit-converted, UTC-aware structures.

Honesty rules:
- Connectivity comes from Traccar's device `status`, not from fix time.
- Ignition is only reported when the position carries an `ignition` attribute; otherwise None.
- Missing values stay None. Nothing is fabricated.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from app.core.units import knots_to_kmh, meters_to_km

MOVING_THRESHOLD_KMH = 3.0  # below this a vehicle is not considered moving (GPS drift)


def parse_ts(value: Any) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


@dataclass(frozen=True)
class NormPosition:
    device_id: int
    lat: float
    lon: float
    speed_kmh: float | None
    course: float | None
    fix_time: datetime | None
    server_time: datetime | None
    ignition: bool | None
    battery_level: float | None
    total_distance_km: float | None
    valid: bool
    address: str | None


def normalise_position(raw: dict) -> NormPosition | None:
    lat, lon = _num(raw.get("latitude")), _num(raw.get("longitude"))
    if lat is None or lon is None or not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
        return None
    if raw.get("deviceId") is None:
        return None
    attrs = raw.get("attributes") or {}
    ign = attrs.get("ignition")
    return NormPosition(
        device_id=int(raw["deviceId"]),
        lat=lat,
        lon=lon,
        speed_kmh=knots_to_kmh(_num(raw.get("speed"))),
        course=_num(raw.get("course")),
        fix_time=parse_ts(raw.get("fixTime")),
        server_time=parse_ts(raw.get("serverTime")),
        ignition=ign if isinstance(ign, bool) else None,
        battery_level=_num(attrs.get("batteryLevel")),
        total_distance_km=meters_to_km(_num(attrs.get("totalDistance"))),
        valid=bool(raw.get("valid", False)),
        address=raw.get("address"),
    )


def classify_status(device_status: str | None, pos: NormPosition | None, disabled: bool = False) -> str:
    """Return one of: offline, unknown, inactive, moving, idling, parked.

    `idling` requires a verified ignition=True; without ignition data a stationary
    online vehicle is reported as `parked`, never `idling`.
    """
    if disabled:
        return "inactive"
    if device_status != "online":
        return "offline" if device_status == "offline" else "unknown"
    if pos is None:
        return "unknown"
    if pos.speed_kmh is not None and pos.speed_kmh >= MOVING_THRESHOLD_KMH:
        return "moving"
    if pos.ignition is True:
        return "idling"
    return "parked"


def normalise_trip(raw: dict) -> dict:
    return {
        "device_id": raw.get("deviceId"),
        "start_time": parse_ts(raw.get("startTime")),
        "end_time": parse_ts(raw.get("endTime")),
        "distance_km": meters_to_km(_num(raw.get("distance"))),
        "duration_s": _num(raw.get("duration")),
        "avg_speed_kmh": knots_to_kmh(_num(raw.get("averageSpeed"))),
        "max_speed_kmh": knots_to_kmh(_num(raw.get("maxSpeed"))),
        "start_lat": _num(raw.get("startLat")), "start_lon": _num(raw.get("startLon")),
        "end_lat": _num(raw.get("endLat")), "end_lon": _num(raw.get("endLon")),
        "start_address": raw.get("startAddress"), "end_address": raw.get("endAddress"),
        "spent_fuel_l": _num(raw.get("spentFuel")),  # often 0/absent without a fuel sensor
    }


def normalise_stop(raw: dict) -> dict:
    return {
        "device_id": raw.get("deviceId"),
        "start_time": parse_ts(raw.get("startTime")),
        "end_time": parse_ts(raw.get("endTime")),
        "duration_s": _num(raw.get("duration")),
        "lat": _num(raw.get("lat")), "lon": _num(raw.get("lon")),
        "address": raw.get("address"),
    }
