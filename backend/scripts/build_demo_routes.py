"""Build road-following routes for the DEMO fleet simulator. Run once (needs internet):

    cd backend
    python scripts/build_demo_routes.py

Asks the public OSRM demo server (OpenStreetMap road data) for a driving route through each
loop of waypoints below and writes the road geometry, with the street name of every stretch, to:
    backend/app/demo_routes.json        (used by app/demo.py, DEMO_MODE)
    frontend/src/lib/demoRoutes.json    (used by the landing-page demo map)

Only standard library is used. Re-run after editing LOOPS to change where demo vehicles drive.
Map data © OpenStreetMap contributors, ODbL. The OSRM demo server is for light use only:
this makes one request per loop.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT_BACKEND = ROOT / "backend" / "app" / "demo_routes.json"
OUT_FRONTEND = ROOT / "frontend" / "src" / "lib" / "demoRoutes.json"
OSRM = "https://router.project-osrm.org/route/v1/driving/"

# (name, [(lat, lon), ...]) - each loop is driven start -> ... -> back to start.
# Points are snapped to the nearest road by OSRM, so they only need to be roughly right.
LOOPS: list[tuple[str, list[tuple[float, float]]]] = [
    ("CBD - Eastlea - Msasa", [(-17.8292, 31.0522), (-17.8270, 31.0750), (-17.8340, 31.1150), (-17.8440, 31.0900)]),
    ("Avondale - Borrowdale", [(-17.8292, 31.0522), (-17.8010, 31.0420), (-17.7720, 31.0600), (-17.7520, 31.0880), (-17.7900, 31.0750)]),
    ("Southerton - Waterfalls", [(-17.8292, 31.0522), (-17.8580, 31.0410), (-17.8800, 31.0300), (-17.8650, 31.0100), (-17.8400, 31.0200)]),
    ("Belvedere - Westgate", [(-17.8292, 31.0522), (-17.8300, 31.0200), (-17.7930, 30.9850), (-17.8100, 31.0050)]),
]


def fetch_loop(points: list[tuple[float, float]]) -> tuple[list[list[float]], list[str]]:
    """Road geometry for the loop plus, for each segment (point i -> i+1), the name of the road it is on."""
    closed = points + [points[0]]
    coords = ";".join(f"{lon},{lat}" for lat, lon in closed)
    url = f"{OSRM}{coords}?overview=false&steps=true&geometries=geojson&continue_straight=true"
    req = urllib.request.Request(url, headers={"User-Agent": "intrafleet-demo-route-builder/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("code") != "Ok" or not data.get("routes"):
        raise RuntimeError(f"OSRM said {data.get('code')}: {data.get('message', '')}")
    pts: list[list[float]] = []
    roads: list[str] = []  # roads[i] = road of the segment that starts at pts[i]
    for leg in data["routes"][0]["legs"]:
        for step in leg["steps"]:
            name = (step.get("name") or step.get("ref") or "").strip()
            for lon, lat in step["geometry"]["coordinates"]:
                p = [round(lat, 6), round(lon, 6)]
                if pts and pts[-1] == p:
                    continue
                if pts:
                    roads.append(name)
                pts.append(p)
    roads.append(roads[-1] if roads else "")  # closing segment back to the start
    return pts, roads


def main() -> int:
    loops, names, roads = [], [], []
    for name, pts in LOOPS:
        print(f"Routing {name} ...", end=" ", flush=True)
        try:
            geom, road_names = fetch_loop(pts)
        except Exception as e:  # network, rate limit, bad response
            print(f"failed: {e}")
            print("Nothing written. Check your internet connection and try again.")
            return 1
        print(f"{len(geom)} points, {len(set(n for n in road_names if n))} named roads")
        loops.append(geom)
        roads.append(road_names)
        names.append(name)
        time.sleep(1)  # be polite to the shared demo server
    doc = {
        "source": "osrm",
        "attribution": "Road geometry from OSRM, map data © OpenStreetMap contributors (ODbL)",
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "names": names,
        "loops": loops,
        "roads": roads,
    }
    text = json.dumps(doc, separators=(",", ":"))
    for path in (OUT_BACKEND, OUT_FRONTEND):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"Wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
