"""Normalise raw Traccar JSON into internal, unit-converted, UTC-aware structures.

Honesty rules:
- Connectivity comes from Traccar's device `status`, not from fix time.
- Ignition is only reported when the position carries an `ignition` attribute; otherwise None.
- Missing values stay None. Nothing is fabricated.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.units import knots_to_kmh, meters_to_km

# A stationary tracker still reports small speeds from GPS jitter: a parked FMC920 showed 6-10 km/h while staying
# within about 20 m. Slow driving has the same speeds, so between these two the distance covered decides.
STILL_KMH = 3.0  # below this: not moving
MOVING_THRESHOLD_KMH = 12.0  # from this: moving
TRAVEL_WINDOW = timedelta(seconds=60)
TRAVELLED_M = 30.0
# A parked tracker with the ignition off reports about once an hour, but Traccar calls it "unknown" after 10 minutes.
PARKED_REPORT_GAP = timedelta(minutes=70)
# With the ignition off, only a clear speed counts: the vehicle is being towed or the ignition wire isn't connected.
MOVING_IGNITION_OFF_KMH = 25.0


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


def needs_travel_check(pos: NormPosition | None) -> bool:
    """True when the speed alone can't tell slow driving from GPS jitter."""
    return (pos is not None and pos.fix_time is not None and pos.ignition is not False
            and pos.speed_kmh is not None and STILL_KMH <= pos.speed_kmh < MOVING_THRESHOLD_KMH)


def travelled_m(latest: NormPosition, history: list[NormPosition], window: timedelta = TRAVEL_WINDOW) -> float:
    """Distance from the latest position to the farthest one fixed within `window` before it."""
    if latest.fix_time is None:
        return 0.0
    m_per_deg = 111_320.0
    return max((math.hypot((p.lat - latest.lat) * m_per_deg,
                           (p.lon - latest.lon) * m_per_deg * math.cos(math.radians(latest.lat)))
                for p in history
                if p.fix_time is not None and latest.fix_time - window <= p.fix_time <= latest.fix_time),
               default=0.0)


def trail_points(history: list[NormPosition], min_step_m: float = 8.0) -> list[list[float]]:
    """[lon, lat] line through every recorded position, oldest first, without the scribble a parked vehicle leaves."""
    out: list[list[float]] = []
    for p in sorted((x for x in history if x.fix_time is not None and x.valid), key=lambda x: x.fix_time):
        if p.ignition is False and (p.speed_kmh or 0) < MOVING_IGNITION_OFF_KMH:
            continue
        if out:
            dx = (p.lon - out[-1][0]) * 111_320.0 * math.cos(math.radians(p.lat))
            if math.hypot(dx, (p.lat - out[-1][1]) * 111_320.0) < min_step_m:
                continue
        out.append([p.lon, p.lat])
    return out


def classify_status(device_status: str | None, pos: NormPosition | None, disabled: bool = False,
                    travelled: float | None = None, silent_for: timedelta | None = None) -> str:
    """Return one of: offline, unknown, inactive, moving, idling, parked.

    `idling` requires a verified ignition=True; without ignition data a stationary
    online vehicle is reported as `parked`, never `idling`.
    `travelled` is the recent distance in metres, used only when needs_travel_check(pos).
    `silent_for` is the time since the last report: with the ignition off, hourly reports are normal.
    """
    if disabled:
        return "inactive"
    if device_status != "online" and pos is not None and pos.ignition is False and silent_for is not None:
        return "parked" if silent_for <= PARKED_REPORT_GAP else "offline"
    if device_status != "online":
        return "offline" if device_status == "offline" else "unknown"
    if pos is None:
        return "unknown"
    threshold = MOVING_IGNITION_OFF_KMH if pos.ignition is False else MOVING_THRESHOLD_KMH
    if pos.speed_kmh is not None and pos.speed_kmh >= threshold:
        return "moving"
    if needs_travel_check(pos) and travelled is not None and travelled >= TRAVELLED_M:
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
