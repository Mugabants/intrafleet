"""Reusable analytics. Pure functions; every one returns None when inputs are insufficient.

Formulas (see docs/ANALYTICS.md):
- average speed          = distance_km / moving_hours  (None if moving_hours == 0)
- utilisation %          = moving_seconds / available_seconds * 100
- fuel efficiency        = litres / distance_km * 100   (L/100km)  [needs distance >= MIN_DISTANCE_KM]
- fuel cost per km       = total_cost / distance_km
- driver score           = 100 - sum(weight_i * count_i / per_100km_normaliser), clamped 0..100
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Literal

MIN_DISTANCE_KM = 10.0  # below this, efficiency figures are too noisy to show

FuelSource = Literal["measured", "estimated", "purchased"]


def average_speed_kmh(distance_km: float | None, moving_seconds: float | None) -> float | None:
    if distance_km is None or not moving_seconds or moving_seconds <= 0:
        return None
    return distance_km / (moving_seconds / 3600.0)


def utilisation_pct(moving_seconds: float | None, available_seconds: float | None) -> float | None:
    if moving_seconds is None or not available_seconds or available_seconds <= 0:
        return None
    return max(0.0, min(100.0, moving_seconds / available_seconds * 100.0))


def fuel_efficiency_l_per_100km(litres: float | None, distance_km: float | None) -> float | None:
    if litres is None or distance_km is None or distance_km < MIN_DISTANCE_KM or litres < 0:
        return None
    return litres / distance_km * 100.0


def fuel_cost_per_km(total_cost: float | None, distance_km: float | None) -> float | None:
    if total_cost is None or distance_km is None or distance_km < MIN_DISTANCE_KM:
        return None
    return total_cost / distance_km


def estimate_fuel_litres(distance_km: float | None, baseline_l_per_100km: float | None) -> float | None:
    """ESTIMATED fuel from configured baseline efficiency. Must be labelled 'estimated' in the UI."""
    if distance_km is None or baseline_l_per_100km is None or baseline_l_per_100km <= 0:
        return None
    return distance_km * baseline_l_per_100km / 100.0


@dataclass
class FuelFigure:
    litres: float | None
    source: FuelSource | None
    confidence: Literal["high", "medium", "low", "none"]


def best_fuel_figure(measured: float | None, purchased: float | None, estimated: float | None) -> FuelFigure:
    """Pick one figure for display with explicit provenance. Never blends sources."""
    if measured is not None:
        return FuelFigure(measured, "measured", "high")
    if purchased is not None:
        return FuelFigure(purchased, "purchased", "medium")
    if estimated is not None:
        return FuelFigure(estimated, "estimated", "low")
    return FuelFigure(None, None, "none")


def fuel_anomaly(estimated_l: float | None, actual_l: float | None, *, source: FuelSource | None,
                 tolerance: float = 0.25) -> bool | None:
    """Flag when actual deviates from estimate by > tolerance. Only for measured/purchased actuals;
    returns None (cannot assess) otherwise."""
    if source not in ("measured", "purchased") or estimated_l is None or actual_l is None or estimated_l <= 0:
        return None
    return abs(actual_l - estimated_l) / estimated_l > tolerance


@dataclass
class DriverScoreConfig:
    # penalty points per event per 100 km driven
    weights: dict[str, float] = field(default_factory=lambda: {
        "speeding": 4.0, "harsh_braking": 3.0, "harsh_acceleration": 3.0, "excessive_idling": 1.0})


@dataclass
class DriverScore:
    score: float | None
    penalties: dict[str, float]
    unavailable_events: list[str]


def driver_score(distance_km: float | None, event_counts: dict[str, int | None],
                 config: DriverScoreConfig | None = None) -> DriverScore:
    """Explainable score. Event types whose count is None (device cannot report them) are excluded
    and listed in `unavailable_events`, rather than being counted as zero."""
    cfg = config or DriverScoreConfig()
    if distance_km is None or distance_km < MIN_DISTANCE_KM:
        return DriverScore(None, {}, [k for k, v in event_counts.items() if v is None])
    penalties: dict[str, float] = {}
    unavailable: list[str] = []
    for name, weight in cfg.weights.items():
        count = event_counts.get(name)
        if count is None:
            unavailable.append(name)
            continue
        penalties[name] = weight * count / distance_km * 100.0
    if len(unavailable) == len(cfg.weights):
        return DriverScore(None, {}, unavailable)
    return DriverScore(max(0.0, min(100.0, 100.0 - sum(penalties.values()))), penalties, unavailable)


def route_adherence_pct(points_total: int, points_within_corridor: int, planned_route_configured: bool) -> float | None:
    if not planned_route_configured or points_total <= 0:
        return None
    return points_within_corridor / points_total * 100.0


def sum_or_none(values: Iterable[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) if vals else None
