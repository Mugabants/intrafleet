"""The last road a vehicle drove on. Pure functions, no database or network.

A parked vehicle is usually in the road it was last driving on, even when it stands in a yard with another road closer
by. So the road is taken from the drive, not from where the vehicle came to rest."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Iterable

from app.roads.lookup import M_PER_DEG, RoadMap
from app.traccar.normalise import NormPosition
from app.usage.tracks import segments

ON_ROAD_KM = 0.04        # driven along a road for this long: not just crossing it
ARRIVED_KM = 0.015       # enough for the last road of all, where the vehicle may have parked soon after turning in
LEFT_UNNAMED_KM = 0.06   # driven along an unnamed road for this long: it has left the named one
LEFT_KM = 0.3            # driven this far without being on any known road: the same
NEARBY_M = 2000.0        # "off Main Road" up to here, then "last on Main Road"


@dataclass(frozen=True)
class LastRoad:
    name: str
    at: datetime         # when, and where, it was last on that road
    lat: float
    lon: float
    left: bool = False   # it has since driven on along a road without a name


def follow(before: LastRoad | None, history: Iterable[NormPosition], roads: RoadMap) -> LastRoad | None:
    """The last named road after driving `history`. `before` is the answer so far: anything up to then is skipped."""
    now, trial, trial_km, unnamed_km, off_km = before, None, 0.0, 0.0, 0.0
    trial_end: NormPosition | None = None
    for s in segments(history):
        p = s.b
        if before is not None and p.fix_time <= before.at:
            continue
        gap = s.seconds is None  # no telling which roads it took in between
        m = roads.match(p.lat, p.lon, p.course)
        name = m.name if m else None
        off_km += s.km
        unnamed_km = unnamed_km + s.km if m and name is None and not gap else 0.0
        if name is None:
            trial, trial_km = None, 0.0
            if now and (unnamed_km >= LEFT_UNNAMED_KM or off_km > LEFT_KM):
                now = replace(now, left=True)
            continue
        if now and name == now.name:
            now, off_km = LastRoad(name, p.fix_time, p.lat, p.lon), 0.0
            trial, trial_km = None, 0.0
            continue
        trial_km = trial_km + s.km if name == trial and not gap else 0.0
        trial, trial_end = name, p
        if trial_km >= ON_ROAD_KM:
            now, off_km = LastRoad(name, p.fix_time, p.lat, p.lon), 0.0
            trial, trial_km = None, 0.0
    if trial and (now is None or trial_km >= ARRIVED_KM):
        now = LastRoad(trial, trial_end.fix_time, trial_end.lat, trial_end.lon)
    return now


def road_text(last: LastRoad | None, lat: float, lon: float, roads: RoadMap) -> str | None:
    """What to show for a vehicle that is now at lat, lon. None: not known, or the map doesn't reach there."""
    if last is None or not roads.covers(lat, lon):
        return None
    if not last.left:
        return last.name
    away = math.hypot(lat - last.lat, (lon - last.lon) * math.cos(math.radians(lat))) * M_PER_DEG
    return f"Unnamed road, {'off' if away <= NEARBY_M else 'last on'} {last.name}"
