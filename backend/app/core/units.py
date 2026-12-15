"""Unit conversions for Traccar data. Traccar speed = knots, distance = meters, duration = seconds."""
from __future__ import annotations

KNOTS_TO_KMH = 1.852
METERS_PER_KM = 1000.0


def knots_to_kmh(knots: float | None) -> float | None:
    return None if knots is None else knots * KNOTS_TO_KMH


def meters_to_km(meters: float | None) -> float | None:
    return None if meters is None else meters / METERS_PER_KM


def l_per_100km_to_km_per_l(v: float | None) -> float | None:
    if v is None or v <= 0:
        return None
    return 100.0 / v


def km_per_l_to_l_per_100km(v: float | None) -> float | None:
    if v is None or v <= 0:
        return None
    return 100.0 / v
