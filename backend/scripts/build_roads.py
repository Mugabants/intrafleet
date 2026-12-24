"""Build app/roads/roads.bin.gz: the road map used to say which road a vehicle is on. Run on a PC, not the server:

    pip install osmium
    python backend/scripts/build_roads.py zimbabwe-latest.osm.pbf

Get the map from https://download.geofabrik.de/africa/zimbabwe.html (about 180 MB). Run it again with a newer map to
pick up roads that have since been named. Map data (c) OpenStreetMap contributors, ODbL: the result stays under the
same licence.

Kept: every named or numbered road, and the parts of unnamed roads close to one, so that a vehicle in an unnamed side
street isn't put on the named road beside it. Driveways, parking lanes and farm tracks are left out unless named: a
vehicle that parks in a yard was last on the road outside it. See app/roads/lookup.py for the file's layout.
"""
from __future__ import annotations

import gzip
import json
import math
import sys
from pathlib import Path

import osmium

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.roads.lookup import DATA, UNIT, area_id, index  # noqa: E402

ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "road"}
LINKS = {f"{k}_link" for k in ("motorway", "trunk", "primary", "secondary", "tertiary")}
IF_NAMED = LINKS | {"service", "track", "pedestrian"}
TOLERANCE_M = 2.0  # a road's line may be simplified by this much
NEAR_DEG = 0.0006  # unnamed roads are kept to within one or two of these (about 65 m) of a named one


def road_name(tags) -> str:
    name = tags.get("name:en") or tags.get("name") or tags.get("ref") or ""
    return " / ".join(p.strip() for p in name.split(";") if p.strip())[:80]


def simplify(pts: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Douglas-Peucker, without recursion."""
    keep, stack = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    kx = math.cos(math.radians(pts[0][0] * UNIT)) * UNIT * 111_320
    ky = UNIT * 111_320
    while stack:
        i, j = stack.pop()
        (ay, ax), (by, bx) = pts[i], pts[j]
        dx, dy = (bx - ax) * kx, (by - ay) * ky
        n = dx * dx + dy * dy
        worst, at = 0.0, None
        for k in range(i + 1, j):
            px, py = (pts[k][1] - ax) * kx, (pts[k][0] - ay) * ky
            t = max(0.0, min(1.0, (px * dx + py * dy) / n)) if n else 0.0
            d = math.hypot(px - t * dx, py - t * dy)
            if d > worst:
                worst, at = d, k
        if at is not None and worst > TOLERANCE_M:
            keep.add(at)
            stack += [(i, at), (at, j)]
    return [pts[k] for k in sorted(keep)]


def near_cells(a: tuple[int, int], b: tuple[int, int]):
    """The small squares a stretch of road passes through."""
    n = max(1, math.ceil(max(abs(b[0] - a[0]), abs(b[1] - a[1])) * UNIT / (NEAR_DEG / 2)))
    for i in range(n + 1):
        yield (math.floor((a[0] + (b[0] - a[0]) * i / n) * UNIT / NEAR_DEG),
               math.floor((a[1] + (b[1] - a[1]) * i / n) * UNIT / NEAR_DEG))


def main(pbf: str) -> None:
    named: list[tuple[str, list[tuple[int, int]]]] = []
    unnamed: list[list[tuple[int, int]]] = []
    areas: set[int] = set()
    ways = (osmium.FileProcessor(pbf, osmium.osm.NODE | osmium.osm.WAY).with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.KeyFilter("highway")))
    for w in ways:
        kind, name = w.tags["highway"], road_name(w.tags)
        pts = [(round(n.lat / UNIT), round(n.lon / UNIT)) for n in w.nodes if n.location.valid()]
        areas.update(area_id(a * UNIT, o * UNIT) for a, o in pts)
        if len(pts) < 2 or not (kind in ROADS or (name and kind in IF_NAMED)):
            continue
        if name:
            named.append((name, simplify(pts)))
        else:
            unnamed.append(simplify(pts))

    near = {(y + dy, x + dx) for _, pts in named for a, b in zip(pts, pts[1:]) for y, x in near_cells(a, b)
            for dy in (-1, 0, 1) for dx in (-1, 0, 1)}
    names = sorted({n for n, _ in named})
    number = {n: i for i, n in enumerate(names)}
    lines = [(number[n], a, b) for n, pts in named for a, b in zip(pts, pts[1:])]
    lines += [(-1, a, b) for pts in unnamed for a, b in zip(pts, pts[1:]) if any(c in near for c in near_cells(a, b))]

    cells, starts, segs = index(lines)
    head = {"source": Path(pbf).name, "attribution": "Map data (c) OpenStreetMap contributors, ODbL",
            "names": names, "areas": sorted(areas),
            "cells": len(cells), "lines": len(segs) // 5}
    with gzip.GzipFile(DATA, "wb", mtime=0) as f:
        f.write(json.dumps(head, ensure_ascii=False).encode() + b"\n")
        for a in (cells, starts, segs):
            if sys.byteorder == "big":
                a.byteswap()
            f.write(a.tobytes())
    print(f"{len(names)} road names, {len(lines)} stretches ({sum(n < 0 for n, _, _ in lines)} unnamed), "
          f"{len(segs) // 5} rows, {DATA.stat().st_size / 1e6:.1f} MB: {DATA}")


if __name__ == "__main__":
    main(sys.argv[1])
