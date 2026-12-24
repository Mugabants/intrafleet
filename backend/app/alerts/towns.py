"""Which towns has a vehicle entered since it left its zone? Pure logic, no database or network.

Like a zone (see geofence.py), a change counts after 2 readings in a row. A town is told once: driving in and out at
its edge doesn't repeat it until the vehicle has been away from it for AGAIN_AFTER, or has been home in between."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Callable, Iterable

from app.alerts.geofence import SETTLE_AFTER
from app.traccar.normalise import NormPosition

HOME = "*"     # inside one of the vehicle's own zones
NOWHERE = ""   # outside them, and not in a town
AGAIN_AFTER = timedelta(hours=1)


@dataclass(frozen=True)
class TownState:
    current: str | None = None  # None until the first settled reading, which raises nothing
    pending: str | None = None
    streak: int = 0
    seen: dict[str, datetime] = field(default_factory=dict)  # when it was last in each town told about lately


def evaluate_towns(state: TownState, positions: Iterable[NormPosition],
                   where: Callable[[NormPosition], str]) -> tuple[TownState, list[tuple[str, NormPosition]]]:
    """`where` gives a town's name, HOME or NOWHERE. Returns the new state and the (town, position) entries."""
    current, pending, streak, seen = state.current, state.pending, state.streak, dict(state.seen)
    events: list[tuple[str, NormPosition]] = []
    for p in sorted((p for p in positions if p.fix_time is not None), key=lambda p: p.fix_time):
        here = where(p)
        if here != current:
            streak = streak + 1 if here == pending else 1
            pending = here
            if streak < SETTLE_AFTER:
                continue
            last = seen.get(here)
            if current is not None and here not in (HOME, NOWHERE) and (last is None or p.fix_time - last > AGAIN_AFTER):
                events.append((here, p))
            current = here
        pending, streak = None, 0
        if here == HOME:
            seen.clear()
        elif here != NOWHERE:
            seen[here] = p.fix_time
        seen = {k: t for k, t in seen.items() if p.fix_time - t <= AGAIN_AFTER}
    return TownState(current, pending, streak, seen), events
