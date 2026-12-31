"""When an engine may be cut off, and what the tracker's answer means. The tracker switches a relay through its
digital output 1 (Teltonika `setdigout`); a Teltonika FMC920 has one output.

The ignition reading is not used: it has been seen Off at driving speed. Only GPS decides that a vehicle stands still."""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from app.traccar.normalise import (MOVING_THRESHOLD_KMH, PARKED_REPORT_GAP, STILL_KMH, TRAVEL_WINDOW, TRAVELLED_M,
                                   NormPosition, travelled_m)

STANDING = timedelta(minutes=2)  # a vehicle that drove more recently than this may be waiting in traffic
# setdigout <on> <seconds, 0 = no end> <km/h>: above that speed the tracker itself doesn't switch. It covers the moments
# between the last report and the command arriving. A parked tracker shows up to 10 km/h of GPS jitter.
MAX_KMH = 10
COMMAND = {"cut": f"setdigout 1 0 {MAX_KMH}", "restore": "setdigout 0"}

MOVING = "The vehicle is moving. The engine can only be cut off while it's parked."
JUST_MOVED = "The vehicle was moving less than 2 minutes ago. Try again once it has stood still for 2 minutes."
MOVED = (MOVING, JUST_MOVED)
NO_FIX = "The tracker has no GPS fix, so there's no telling whether the vehicle is moving. Try again in a few minutes."


def history_start(pos: NormPosition, now: datetime) -> datetime:
    """How far back why_not() needs to see."""
    start = now - STANDING
    if pos.speed_kmh is not None and pos.speed_kmh >= STILL_KMH:
        start = min(start, pos.fix_time - TRAVEL_WINDOW)
    return start


def why_not(pos: NormPosition | None, history: list[NormPosition], now: datetime) -> str | None:
    """Why the engine may not be cut off now, or None if it may."""
    if pos is None or pos.fix_time is None:
        return "This vehicle hasn't reported a position yet."
    if not pos.valid or pos.speed_kmh is None:  # without a fix, trackers repeat the last place at 0 km/h
        return NO_FIX
    if now - pos.fix_time > PARKED_REPORT_GAP:
        return "The vehicle last reported too long ago to know whether it's moving."
    if pos.speed_kmh >= MOVING_THRESHOLD_KMH or (pos.speed_kmh >= STILL_KMH and travelled_m(pos, history) >= TRAVELLED_M):
        return MOVING
    recent = [p for p in history if p.fix_time is not None and now - STANDING <= p.fix_time <= pos.fix_time]
    if (any((p.speed_kmh or 0) >= MOVING_THRESHOLD_KMH for p in recent)
            or travelled_m(pos, recent, STANDING) >= TRAVELLED_M):
        return JUST_MOVED
    return None


SWITCHED = {"cut": re.compile(r"DOUT1:\s*(Already set to )?(1|ON)\b", re.I),
            "restore": re.compile(r"DOUT1:\s*(Already set to )?(0|OFF)\b", re.I)}
REFUSALS = [("NOFIX", "The tracker refused: it has no GPS fix."),
            ("IGNORED", "The tracker ignored the command."),
            ("SCENARIO", "The tracker refused: another feature in its settings controls the relay."),
            ("disabled", "The tracker refused: its relay output is switched off in its settings."),
            ("Bad Syntax", "The tracker didn't understand the command.")]


def read_reply(action: str, text: str) -> tuple[str, str | None] | None:
    """("confirmed", None), ("refused", why), or None when the tracker is answering something else."""
    if SWITCHED[action].search(text):
        return "confirmed", None
    if "DOUT1" in text or text.startswith("ERR"):
        for mark, why in REFUSALS:
            if mark.lower() in text.lower():
                return "refused", why
    return None
