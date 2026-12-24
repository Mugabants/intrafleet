"""Which road is this position on? Answered from a road map kept on our own server, so no vehicle's location is ever
sent to anyone. The map is roads.bin.gz, made by scripts/build_roads.py from OpenStreetMap
(data (c) OpenStreetMap contributors, ODbL).

The file: one line of JSON (names, areas, counts), then three arrays. `cells` are the numbers of the map squares that
have roads in them, in order; `starts[i]` is where square i's lines begin in `lines`; each line is five numbers: which
name (-1 = no name), then lat, lon, lat, lon in units of UNIT degrees."""
from __future__ import annotations

import gzip
import json
import math
import sys
from array import array
from bisect import bisect_left
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).with_name("roads.bin.gz")
UNIT = 1e-5       # about a metre
CELL_DEG = 0.003  # map squares of about 330 m
AREA_DEG = 0.1    # the areas the map covers, in squares of about 11 km
M_PER_DEG = 111_320.0

REACH_M = 35.0          # GPS is off by several metres, and the map's line is the middle of the road
WRONG_WAY_M = 40.0      # driving across a road counts as this much further from it
ALONG_DEG = 35.0


def _square(lat: float, lon: float, size: float) -> int:
    return (math.floor(lat / size) + 1_000_000) * 10_000_000 + math.floor(lon / size) + 1_000_000


def cell_id(lat: float, lon: float) -> int:
    return _square(lat, lon, CELL_DEG)


def area_id(lat: float, lon: float) -> int:
    return _square(lat, lon, AREA_DEG)


def cells_along(lat1: float, lon1: float, lat2: float, lon2: float) -> set[int]:
    """Every map square a straight line passes through (sampled closely enough to miss only slivers)."""
    n = max(1, math.ceil(max(abs(lat2 - lat1), abs(lon2 - lon1)) / (CELL_DEG / 8)))
    return {cell_id(lat1 + (lat2 - lat1) * i / n, lon1 + (lon2 - lon1) * i / n) for i in range(n + 1)}


def index(lines: list[tuple[int, tuple[int, int], tuple[int, int]]]) -> tuple[array, array, array]:
    """(name number, end, end) lines, sorted into map squares: the three arrays of the file."""
    rows = sorted((c, n, *a, *b) for n, a, b in lines
                  for c in cells_along(a[0] * UNIT, a[1] * UNIT, b[0] * UNIT, b[1] * UNIT))
    cells, starts, out = array("q"), array("i"), array("i")
    for i, (c, *line) in enumerate(rows):
        if not cells or cells[-1] != c:
            cells.append(c)
            starts.append(i)
        out.extend(line)
    starts.append(len(rows))
    return cells, starts, out


@dataclass(frozen=True)
class Match:
    name: str | None  # None: on a road the map has no name for
    metres: float
    along: bool       # heading the way the road runs, rather than across it


class RoadMap:
    def __init__(self, names: list[str], areas: set[int], cells: array, starts: array, lines: array) -> None:
        self.names, self._areas, self._cells, self._starts, self._lines = names, areas, cells, starts, lines

    @classmethod
    def build(cls, ways: list[tuple[str, list[tuple[float, float]]]]) -> "RoadMap":
        names = sorted({n for n, _ in ways if n})
        lines = []
        for n, pts in ways:
            p = [(round(a / UNIT), round(o / UNIT)) for a, o in pts]
            lines += [(names.index(n) if n else -1, a, b) for a, b in zip(p, p[1:])]
        return cls(names, {area_id(a, o) for _, pts in ways for a, o in pts}, *index(lines))

    @classmethod
    def load(cls, path: Path) -> "RoadMap":
        with gzip.open(path, "rb") as f:
            head = json.loads(f.readline())
            arrays = []
            for kind, n in (("q", head["cells"]), ("i", head["cells"] + 1), ("i", head["lines"] * 5)):
                a = array(kind)
                a.frombytes(f.read(n * a.itemsize))
                if sys.byteorder == "big":
                    a.byteswap()
                arrays.append(a)
        return cls(head["names"], set(head["areas"]), *arrays)

    def covers(self, lat: float, lon: float) -> bool:
        return area_id(lat, lon) in self._areas

    def match(self, lat: float, lon: float, course: float | None = None) -> Match | None:
        """The road at a position, or None when there is none within reach. `course` is the heading while driving: it
        keeps a vehicle on its own road where another one crosses."""
        ky = M_PER_DEG
        kx = ky * math.cos(math.radians(lat))
        dy, dx = REACH_M / ky, REACH_M / kx
        best: tuple[float, int, float, bool] | None = None
        for cell in {cell_id(lat + a, lon + o) for a in (-dy, dy) for o in (-dx, dx)}:
            i = bisect_left(self._cells, cell)
            if i == len(self._cells) or self._cells[i] != cell:
                continue
            for j in range(self._starts[i] * 5, self._starts[i + 1] * 5, 5):
                n, y1, x1, y2, x2 = self._lines[j:j + 5]
                ay, ax = (y1 * UNIT - lat) * ky, (x1 * UNIT - lon) * kx
                by, bx = (y2 * UNIT - lat) * ky, (x2 * UNIT - lon) * kx
                vy, vx = by - ay, bx - ax
                length = vx * vx + vy * vy
                t = max(0.0, min(1.0, -(ax * vx + ay * vy) / length)) if length else 0.0
                d = math.hypot(ax + t * vx, ay + t * vy)
                if d > REACH_M:
                    continue
                across = 0.0
                if course is not None and length:
                    across = abs((course - math.degrees(math.atan2(vx, vy)) + 90) % 180 - 90)  # 0 along, 90 across
                score = d + WRONG_WAY_M * math.sin(math.radians(across))
                if best is None or score < best[0]:
                    best = (score, n, d, across <= ALONG_DEG)
        if best is None:
            return None
        return Match(self.names[best[1]] if best[1] >= 0 else None, best[2], best[3])


@lru_cache(maxsize=1)
def load_roads() -> RoadMap:
    return RoadMap.load(DATA)
