"""Build app/places/places.json.gz: the towns and districts used to say where a vehicle is. Run on a PC, not the server:

    pip install osmium
    python backend/scripts/build_places.py zimbabwe-latest.osm.pbf

Get the map from https://download.geofabrik.de/africa/zimbabwe.html (about 180 MB), the same one as build_roads.py.
Map data (c) OpenStreetMap contributors, ODbL: the result stays under the same licence.

The map has only a centre point for most towns. A town's spread is worked out from its residential streets: every map
square with streets in it that joins up with the centre, and the squares around those, so that the main road along the
edge of a town counts too. Where two towns meet, a square goes to the nearer one, with cities reaching further.
"""
from __future__ import annotations

import collections
import gzip
import json
import math
import re
import sys
from pathlib import Path

import osmium

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.places.lookup import CELL_DEG, DATA, PlaceMap, cell, in_ring, km_between  # noqa: E402

# kind: (how far it may spread, km; always counted around the centre, km; pull where two places meet)
KINDS = {"city": (18.0, 1.5, 2.0), "town": (7.0, 1.0, 1.0), "village": (2.5, 0.6, 0.5)}
PULL = {"Harare": 3.0, "Bulawayo": 3.0}
STREET_M = 100        # streets in a square before it counts as built up
MAIN_STREETS_M = 5000 # a village with this much street is a centre worth an alert
# Well-known places on the main roads that are smaller than that
MAIN = {"Mazowe", "Headlands", "Selous", "Ngundu", "Zaka", "Figtree", "Kezi"}
SKIP = re.compile(r"[?\d\ufffd]|village|camp\b|homestead", re.I)
# Centres the map has as an unnamed town, or not at all (placed from the schools and hospital there)
EXTRA = [("town", "Rushinga", -16.634, 32.021), ("town", "Raffingora", -17.037, 30.438), ("town", "Murehwa", -17.648, 31.787)]
DISTRICT_TOLERANCE_KM = 0.15


def simplify(ring: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Douglas-Peucker, without recursion."""
    keep, stack = {0, len(ring) - 1}, [(0, len(ring) - 1)]
    while stack:
        i, j = stack.pop()
        kx = math.cos(math.radians(ring[i][0]))
        dy, dx = ring[j][0] - ring[i][0], (ring[j][1] - ring[i][1]) * kx
        n, worst, at = dx * dx + dy * dy, 0.0, None
        for k in range(i + 1, j):
            py, px = ring[k][0] - ring[i][0], (ring[k][1] - ring[i][1]) * kx
            t = max(0.0, min(1.0, (px * dx + py * dy) / n)) if n else 0.0
            d = math.hypot(px - t * dx, py - t * dy) * 111.32
            if d > worst:
                worst, at = d, k
        if at is not None and worst > DISTRICT_TOLERANCE_KM:
            keep.add(at)
            stack += [(i, at), (at, j)]
    return [(round(ring[k][0], 4), round(ring[k][1], 4)) for k in sorted(keep)]


def around(c: tuple[int, int], r: int):
    return ((c[0] + i, c[1] + j) for i in range(-r, r + 1) for j in range(-r, r + 1))


def middle(c: tuple[int, int]) -> tuple[float, float]:
    return (c[0] + 0.5) * CELL_DEG, (c[1] + 0.5) * CELL_DEG


def spread(lat: float, lon: float, reach: float, core: float, built: set) -> set:
    """The squares of one place: around its centre, and every built-up one joined to them."""
    r = math.ceil(core / 0.5) + 1
    found = {cell(lat, lon)} | {c for c in around(cell(lat, lon), r) if km_between(lat, lon, *middle(c)) <= core}
    todo = list(found)
    while todo:
        for c in around(todo.pop(), 2):  # over a gap of one square, such as a river or a railway
            if c in built and c not in found and km_between(lat, lon, *middle(c)) <= reach:
                found.add(c)
                todo.append(c)
    return found


def main(pbf: str) -> None:
    districts: list[tuple[str, list]] = []
    for a in (osmium.FileProcessor(pbf).with_areas(osmium.filter.TagFilter(("admin_level", "6")))
              .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA)).with_filter(osmium.filter.KeyFilter("boundary"))):
        if a.tags.get("admin_level") == "6" and "name" in a.tags and "Municipality" not in a.tags["name"]:
            districts.append((a.tags["name"], [simplify([(n.lat, n.lon) for n in ring]) for ring in a.outer_rings()]))
    districts.sort()

    found = list(EXTRA)
    for n in osmium.FileProcessor(pbf, osmium.osm.NODE).with_filter(osmium.filter.KeyFilter("place")):
        name = n.tags.get("name:en") or n.tags.get("name") or ""
        if n.tags["place"] in KINDS and name and not SKIP.search(name):
            found.append((n.tags["place"], name, n.lat, n.lon))
    found = [f for f in found if any(in_ring(f[2], f[3], ring) for _, rings in districts for ring in rings)]
    order = list(KINDS)
    places: list[tuple[str, str, float, float]] = []
    for f in sorted(found, key=lambda f: (order.index(f[0]), f[1])):
        if not any(f[1] == p[1] and km_between(*f[2:], *p[2:]) < 10 for p in places):  # some are on the map twice
            places.append(f)

    street: collections.Counter = collections.Counter()
    ways = (osmium.FileProcessor(pbf, osmium.osm.NODE | osmium.osm.WAY).with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.KeyFilter("highway")))
    for w in ways:
        if w.tags["highway"] in ("residential", "living_street"):
            pts = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
            for a, b in zip(pts, pts[1:]):
                street[cell((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)] += km_between(*a, *b) * 1000
    built = {c for c, m in street.items() if m >= STREET_M}

    owner: dict = {}
    for i, (kind, name, lat, lon) in enumerate(places):
        reach, core, pull = KINDS[kind]
        pull = PULL.get(name, pull)
        squares = spread(lat, lon, reach, core, built)
        for c in squares | {n for s in squares for n in around(s, 1)}:
            # a city or town before a village, which is then its suburb; its own squares before the ones beside them, then the nearer place
            score = (kind == "village", c not in squares, km_between(lat, lon, *middle(c)) / pull)
            if c not in owner or score < owner[c][0]:
                owner[c] = (score, i)
    cells = collections.defaultdict(set)
    for c, (_, i) in owner.items():
        cells[i].add(c)

    out = []
    for i, (kind, name, lat, lon) in enumerate(places):
        if owner[cell(lat, lon)][1] != i:
            continue  # its centre is in a bigger place: a suburb
        runs: list[list[int]] = []
        for y, x in sorted(cells[i]):
            if runs and runs[-1][0] == y and runs[-1][2] == x - 1:
                runs[-1][2] = x
            else:
                runs.append([y, x, x])
        suburb = any(places[owner[n][1]][0] == "city" for c in cells[i] for n in around(c, 2) if n in owner)
        is_main = kind != "village" or name in MAIN or (sum(street[c] for c in cells[i]) >= MAIN_STREETS_M and not suburb)
        out.append([name, round(lat, 5), round(lon, 5), int(is_main), runs])
    data = {"source": Path(pbf).name, "attribution": "Map data (c) OpenStreetMap contributors, ODbL",
            "places": out, "districts": districts}
    with gzip.GzipFile(DATA, "wb", mtime=0) as f:
        f.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    PlaceMap.load(DATA)
    print(f"{len(out)} places ({sum(p[3] for p in out)} main), {len(districts)} districts, {DATA.stat().st_size / 1e3:.0f} KB: {DATA}")


if __name__ == "__main__":
    main(sys.argv[1])
