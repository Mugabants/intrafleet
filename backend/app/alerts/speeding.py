"""When does a vehicle count as speeding? Pure logic, no database or network.

A reading counts as over when its speed is above the limit. An episode starts at the 2nd over reading in a row
(one stray reading is GPS noise) and ends at the first reading at or below the limit. A new episode within
COOLDOWN of the last one ending raises nothing, so a vehicle hovering around the limit doesn't flood anyone.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Literal

from app.traccar.normalise import NormPosition

COOLDOWN = timedelta(minutes=5)
START_AFTER = 2  # over readings in a row


@dataclass(frozen=True)
class WatchState:
    over_streak: int
    open: bool
    last_ended_at: datetime | None
    top_speed_kmh: float = 0.0


@dataclass(frozen=True)
class Episode:
    kind: Literal["start", "update", "end"]
    position: NormPosition
    top_speed_kmh: float


def evaluate(state: WatchState, positions: list[NormPosition], limit_kmh: float) -> tuple[WatchState, list[Episode]]:
    """Run new readings (any order) through the rule; returns the new state and what happened."""
    events: list[Episode] = []
    readings = sorted((p for p in positions if p.speed_kmh is not None and p.fix_time is not None), key=lambda p: p.fix_time)
    for p in readings:
        speed = p.speed_kmh
        if speed > limit_kmh:
            state = replace(state, over_streak=state.over_streak + 1)
            if state.open:
                if speed > state.top_speed_kmh:
                    state = replace(state, top_speed_kmh=speed)
                    events.append(Episode("update", p, speed))
            elif state.over_streak >= START_AFTER and (
                    state.last_ended_at is None or p.fix_time - state.last_ended_at >= COOLDOWN):
                state = replace(state, open=True, top_speed_kmh=speed)
                events.append(Episode("start", p, speed))
        else:
            if state.open:
                events.append(Episode("end", p, state.top_speed_kmh))
                state = replace(state, open=False, last_ended_at=p.fix_time)
            elif state.over_streak >= START_AFTER:  # a spell inside the cooldown still pushes the cooldown on
                state = replace(state, last_ended_at=p.fix_time)
            state = replace(state, over_streak=0, top_speed_kmh=0.0)
    return state, events
