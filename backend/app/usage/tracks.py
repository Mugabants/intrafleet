"""What a vehicle did, worked out from its tracker's positions. Pure functions, no database or network.

Traccar's own summary and trip reports aren't used: on a real FMC920 the summary gave a top speed of 0 and the trip
report timed out. Over three days of driving these rules came to about 3% less than that tracker's own odometer.

- A reading is "moving" by the same rule as the live status: a clear speed, or a slow one that really covers ground.
  GPS drift while parked is neither distance nor speed.
- Distance is added between neighbouring positions where the vehicle was moving at either end.
- After a gap in reports the distance still counts, but there is no telling how long it was driven for, so it is
  left out of driving time and average speed.
- Average speed is therefore the speed while moving: waiting and parking don't pull it down.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable

from app.analytics.engine import average_speed_kmh
from app.traccar.normalise import (MOVING_IGNITION_OFF_KMH, MOVING_THRESHOLD_KMH, STILL_KMH, TRAVEL_WINDOW,
                                   TRAVELLED_M, NormPosition, needs_travel_check)

IMPOSSIBLE_KMH = 250.0               # a jump faster than this is a bad fix
REPORT_GAP = timedelta(minutes=2)    # longer than this between reports: the driving time is unknown
GAP_MOVED_M = 200.0                  # and only a clear change of place counts as distance
STOP = timedelta(minutes=5)          # standing still this long ends a drive
LONG_GAP = timedelta(minutes=30)     # silence this long isn't part of any drive
MIN_DRIVE_KM = 0.2


@dataclass(frozen=True)
class Segment:
    """Movement between two neighbouring positions. seconds is None after a gap in reports."""
    a: NormPosition
    b: NormPosition
    km: float
    seconds: float | None
    top: NormPosition | None  # the faster end that was really moving


@dataclass(frozen=True)
class Totals:
    distance_km: float = 0.0
    timed_km: float = 0.0  # the part of the distance with a known driving time
    moving_seconds: float = 0.0
    top_speed_kmh: float | None = None
    top_speed_at: datetime | None = None

    @property
    def average_speed_kmh(self) -> float | None:
        return average_speed_kmh(self.timed_km, self.moving_seconds)


@dataclass(frozen=True)
class TrackPoint:
    at: datetime
    lat: float
    lon: float
    speed_kmh: float
    course: float | None


@dataclass(frozen=True)
class Drive:
    start: datetime
    end: datetime
    totals: Totals
    points: list[TrackPoint]


def metres(a: NormPosition, b: NormPosition) -> float:
    k = math.cos(math.radians((a.lat + b.lat) / 2))
    return math.hypot((b.lat - a.lat) * 111_320.0, (b.lon - a.lon) * 111_320.0 * k)


def _seconds(a: NormPosition, b: NormPosition) -> float:
    return (b.fix_time - a.fix_time).total_seconds()


def _impossible(a: NormPosition, b: NormPosition) -> bool:
    return metres(a, b) / max(_seconds(a, b), 1.0) * 3.6 > IMPOSSIBLE_KMH


def _clean(history: Iterable[NormPosition]) -> list[NormPosition]:
    """Usable positions, oldest first, one per moment, without fixes the vehicle can't have reached."""
    pts = sorted((p for p in history if p.valid and p.fix_time is not None), key=lambda p: p.fix_time)
    out: list[NormPosition] = []
    for i, p in enumerate(pts):
        if out:
            last = out[-1]
            if p.fix_time == last.fix_time:
                continue
            if _impossible(last, p):
                after = pts[i + 1] if i + 1 < len(pts) else None
                # the next fix sides with this one: it was the earlier fix that was wrong
                if after is None or _impossible(p, after) or not _impossible(last, after):
                    continue
        out.append(p)
    return out


def _moving(pts: list[NormPosition]) -> list[bool]:
    recent: deque[NormPosition] = deque()
    out = []
    for p in pts:
        while recent and p.fix_time - recent[0].fix_time > TRAVEL_WINDOW:
            recent.popleft()
        threshold = MOVING_IGNITION_OFF_KMH if p.ignition is False else MOVING_THRESHOLD_KMH
        out.append((p.speed_kmh or 0.0) >= threshold
                   or (needs_travel_check(p) and any(metres(p, q) >= TRAVELLED_M for q in recent)))
        recent.append(p)
    return out


def _segments(pts: list[NormPosition]) -> list[Segment]:
    moving = _moving(pts)
    out = []
    for i in range(1, len(pts)):
        a, b = pts[i - 1], pts[i]
        if _impossible(a, b):
            continue
        m = metres(a, b)
        fast = [p for p, on in ((a, moving[i - 1]), (b, moving[i])) if on]
        top = max(fast, key=lambda p: p.speed_kmh or 0.0, default=None)
        if b.fix_time - a.fix_time > REPORT_GAP:
            if m >= GAP_MOVED_M:
                out.append(Segment(a, b, m / 1000.0, None, top))
        elif fast and m / _seconds(a, b) * 3.6 >= STILL_KMH:  # else it had already stopped, or not yet left
            out.append(Segment(a, b, m / 1000.0, _seconds(a, b), top))
    return out


def segments(history: Iterable[NormPosition]) -> list[Segment]:
    return _segments(_clean(history))


def totals(segs: Iterable[Segment]) -> Totals:
    km = timed = secs = 0.0
    top: NormPosition | None = None
    for s in segs:
        km += s.km
        if s.seconds is not None:
            timed += s.km
            secs += s.seconds
        if s.top is not None and (top is None or s.top.speed_kmh > top.speed_kmh):
            top = s.top
    return Totals(km, timed, secs, top.speed_kmh if top else None, top.fix_time if top else None)


def drives(history: Iterable[NormPosition]) -> list[Drive]:
    """Separate drives, oldest first, each with the points to replay."""
    pts = _clean(history)
    groups: list[list[Segment]] = []
    for s in _segments(pts):
        if s.b.fix_time - s.a.fix_time > LONG_GAP:
            groups.append([])  # whatever comes next is a new drive
            continue
        if not groups or (groups[-1] and s.a.fix_time - groups[-1][-1].b.fix_time >= STOP):
            groups.append([])
        groups[-1].append(s)
    out = []
    for g in groups:
        t = totals(g)
        if t.distance_km < MIN_DRIVE_KM:
            continue
        start, end = g[0].a.fix_time, g[-1].b.fix_time
        on_route = {p.fix_time for s in g for p in (s.a, s.b)}
        points: list[TrackPoint] = []
        for p in pts:
            if not start <= p.fix_time <= end:
                continue
            if p.fix_time in on_route:
                points.append(TrackPoint(p.fix_time, p.lat, p.lon, p.speed_kmh or 0.0, p.course))
            else:  # waiting: hold it where it stopped instead of drawing GPS drift
                last = points[-1]
                points.append(TrackPoint(p.fix_time, last.lat, last.lon, 0.0, last.course))
        out.append(Drive(start, end, t, points))
    return out
