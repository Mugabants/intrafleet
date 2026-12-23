"""Is a vehicle inside its zone? Pure logic, no database or network.

A zone is a circle: centre and radius in km; a reading on the edge counts as inside. The state only changes after
2 readings in a row on the other side (one stray GPS reading at the edge is noise). The first settled state after a
zone is assigned raises "outside_at_start" if the vehicle is outside, and nothing if it is inside.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Literal

from app.traccar.normalise import NormPosition

SETTLE_AFTER = 2  # readings in a row
EARTH_KM = 6371.0088


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(min(1.0, math.sqrt(a)))


@dataclass(frozen=True)
class ZoneState:
    inside: bool | None      # None until the first settled reading
    streak: int              # readings in a row on the `pending` side
    pending: bool | None = None


@dataclass(frozen=True)
class ZoneEvent:
    kind: Literal["exit", "enter", "outside_at_start"]
    position: NormPosition


def evaluate_zone(state: ZoneState, positions: list[NormPosition], center_lat: float, center_lon: float,
                  radius_km: float) -> tuple[ZoneState, list[ZoneEvent]]:
    events: list[ZoneEvent] = []
    for p in sorted((p for p in positions if p.fix_time is not None), key=lambda p: p.fix_time):
        here = distance_km(center_lat, center_lon, p.lat, p.lon) <= radius_km
        if here == state.inside:
            state = replace(state, streak=0, pending=None)
            continue
        streak = state.streak + 1 if state.pending == here else 1
        state = replace(state, streak=streak, pending=here)
        if streak >= SETTLE_AFTER:
            if state.inside is None:
                if not here:
                    events.append(ZoneEvent("outside_at_start", p))
            else:
                events.append(ZoneEvent("enter" if here else "exit", p))
            state = ZoneState(inside=here, streak=0, pending=None)
    return state, events
