"""Which town or district is this position in? Answered from a list kept on our own server, so no vehicle's location is
ever sent to anyone. The list is places.json.gz, made by scripts/build_places.py from OpenStreetMap
(data (c) OpenStreetMap contributors, ODbL). It covers Zimbabwe only.

A town is the map squares its streets are in, not a circle, so a road that passes well outside it doesn't count."""
from __future__ import annotations

import gzip
import json
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Collection

DATA = Path(__file__).with_name("places.json.gz")
CELL_DEG = 0.005      # map squares of about 550 m
NEAR_KM = 40.0        # "18 km from Norton" up to here
KM_PER_DEG = 111.32

Cell = tuple[int, int]
Ring = list[tuple[float, float]]


def cell(lat: float, lon: float) -> Cell:
    return math.floor(lat / CELL_DEG), math.floor(lon / CELL_DEG)


def km_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    return math.hypot(lat2 - lat1, (lon2 - lon1) * math.cos(math.radians(lat1))) * KM_PER_DEG


def in_ring(lat: float, lon: float, ring: Ring) -> bool:
    inside = False
    for (y1, x1), (y2, x2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > lat) != (y2 > lat) and lon < x1 + (lat - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


@dataclass(frozen=True)
class Place:
    name: str
    lat: float
    lon: float
    main: bool  # a city, town or larger centre: worth an alert


class PlaceMap:
    def __init__(self, places: list[tuple[Place, list[Cell]]], districts: list[tuple[str, list[Ring]]]) -> None:
        self._places = [p for p, _ in places]
        # how far each town reaches, taken as a circle: a big town's edge is nearer than its centre
        self._towns = [(p, math.sqrt(len(cells) / math.pi) * CELL_DEG * KM_PER_DEG) for p, cells in places if p.main]
        self._at = {c: p for p, cells in places for c in cells}
        self._districts = [(name, ring, min(y for y, _ in ring), max(y for y, _ in ring), min(x for _, x in ring),
                            max(x for _, x in ring)) for name, rings in districts for ring in rings]

    @classmethod
    def load(cls, path: Path) -> "PlaceMap":
        with gzip.open(path, "rt", encoding="utf-8") as f:
            d = json.load(f)
        return cls([(Place(name, lat, lon, bool(main)), [(y, x) for y, a, b in runs for x in range(a, b + 1)])
                    for name, lat, lon, main, runs in d["places"]],
                   [(name, [[tuple(pt) for pt in ring] for ring in rings]) for name, rings in d["districts"]])

    def place_at(self, lat: float, lon: float) -> Place | None:
        return self._at.get(cell(lat, lon))

    def town_at(self, lat: float, lon: float) -> str | None:
        """The city, town or larger centre at a position. Small villages don't count."""
        p = self.place_at(lat, lon)
        return p.name if p and p.main else None

    def district_at(self, lat: float, lon: float) -> str | None:
        return next((name for name, ring, s, n, w, e in self._districts
                     if s <= lat <= n and w <= lon <= e and in_ring(lat, lon, ring)), None)

    def text(self, lat: float, lon: float, leaving: Collection[str] = ()) -> str | None:
        """What to call a position: "Norton", or "Zvimba district, 18 km from Norton". None outside Zimbabwe.
        `leaving`: towns not to measure from, as when the vehicle has just left them."""
        here = self.place_at(lat, lon)
        if here:
            return here.name
        district = self.district_at(lat, lon)
        if district is None:
            return None
        _, away, town = min(((km_between(lat, lon, p.lat, p.lon) - reach, km_between(lat, lon, p.lat, p.lon), p.name)
                             for p, reach in self._towns if p.name not in leaving), default=(0.0, math.inf, ""))
        return f"{district} district" + (f", {max(1, round(away))} km from {town}" if away <= NEAR_KM else "")


@lru_cache(maxsize=1)
def load_places() -> PlaceMap:
    return PlaceMap.load(DATA)
