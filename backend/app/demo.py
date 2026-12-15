"""SIMULATED fleet positions for demos. Every record carries is_demo=True. Not GPS data.

Moving vehicles drive closed loops around Harare at a steady speed, so positions, heading and
reported speed agree with each other. Loops come from demo_routes.json: real road geometry after
running scripts/build_demo_routes.py, straight lines between waypoints before that. Everything is a pure function of wall-clock
time and vehicle index, so statuses are stable between refreshes and every client sees the same fleet.
Pattern by index % 5: 0,1 moving · 2 parked · 3 idling (ignition on) · 4 offline.

Keep in sync with frontend/src/lib/demoFleet.ts.
"""
from __future__ import annotations

import bisect
import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

HARARE = (-17.8292, 31.0522)

M_PER_DEG_LAT = 111_320.0
ROUTES_FILE = Path(__file__).with_name("demo_routes.json")


def _load_loops() -> list[tuple[list[tuple[float, float]], list[str] | None]]:
    """Closed loops of (lat, lon), each with the road name per segment when known.
    Road-following with names once scripts/build_demo_routes.py has been run; until then the
    file holds straight lines between waypoints and no road names."""
    data = json.loads(ROUTES_FILE.read_text(encoding="utf-8"))
    roads = data.get("roads") or [None] * len(data["loops"])
    return [([(float(a), float(b)) for a, b in loop], r) for loop, r in zip(data["loops"], roads)]


def _seg_m(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float, float]:
    """east-metres, north-metres, length between two points (local flat approximation)."""
    k = math.cos(math.radians((a[0] + b[0]) / 2))
    dx = (b[1] - a[1]) * M_PER_DEG_LAT * k
    dy = (b[0] - a[0]) * M_PER_DEG_LAT
    return dx, dy, math.hypot(dx, dy)


class _Route:
    """A closed polyline with cumulative distances, so position-at-distance is a binary search."""

    def __init__(self, pts: list[tuple[float, float]], roads: list[str] | None = None):
        if pts[0] != pts[-1]:
            pts = pts + [pts[0]]
        self.pts = pts
        self.roads = roads
        self.cum = [0.0]
        for a, b in zip(pts, pts[1:]):
            self.cum.append(self.cum[-1] + _seg_m(a, b)[2])
        self.total = self.cum[-1] or 1.0

    def road(self, dist_m: float) -> str | None:
        """Road name at dist_m. None when names are unknown, "Unnamed road" when OSM has no name."""
        if not self.roads:
            return None
        j = self._index(dist_m % self.total)
        return (self.roads[j] if j < len(self.roads) else "") or "Unnamed road"

    def _index(self, d: float) -> int:
        return max(0, min(bisect.bisect_right(self.cum, d) - 1, len(self.pts) - 2))

    def at(self, dist_m: float) -> tuple[float, float, float]:
        """lat, lon, heading (deg, 0 = north) at dist_m along the loop."""
        d = dist_m % self.total
        j = self._index(d)
        a, b = self.pts[j], self.pts[j + 1]
        dx, dy, length = _seg_m(a, b)
        f = (d - self.cum[j]) / length if length else 0.0
        heading = (math.degrees(math.atan2(dx, dy)) + 360) % 360
        return a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, heading


ROUTES = [_Route(loop, roads) for loop, roads in _load_loops()]


def _cruise_kmh(i: int) -> float:
    return 34.0 + 7.0 * (i % 3)


def _vehicle_pos(i: int, t: float, moving: bool) -> tuple[float, float, float, str | None]:
    route = ROUTES[i % len(ROUTES)]
    offset_m = 1_700.0 * i  # spread vehicles out along their loop
    d = offset_m + ((_cruise_kmh(i) / 3.6) * t if moving else 0.0)
    return (*route.at(d), route.road(d))


def simulate_live(vehicles, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    t = now.timestamp()
    out = []
    for i, v in enumerate(vehicles):
        kind = i % 5
        moving = kind in (0, 1)
        lat, lon, course, road = _vehicle_pos(i, t, moving)
        status, connectivity, speed, ign = "parked", "online", 0.0, False
        last_update = now
        if moving:
            # small wobble around cruise speed; motion uses the mean so it stays consistent
            status, speed, ign = "moving", _cruise_kmh(i) + 4.0 * math.sin(t / 40.0 + i), True
        elif kind == 3:
            status, ign = "idling", True
        elif kind == 4:
            status, connectivity = "offline", "offline"
            last_update = now - timedelta(hours=3, minutes=i)
            ign = None  # unknown when offline
        out.append({
            "vehicle_id": str(v.id), "registration": v.registration, "name": v.name,
            "status": status, "connectivity": connectivity,
            "last_device_update": last_update.isoformat(),
            "lat": lat, "lon": lon,
            "road": road, "address": None,
            "speed_kmh": round(speed, 1) if status != "offline" else None,
            "course": course if moving else None,
            "ignition": ign,
            "battery_level": None,
            "last_fix": last_update.isoformat(),
            "is_demo": True,
        })
    return out
