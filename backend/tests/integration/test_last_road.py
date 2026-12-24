"""The last road is saved for each vehicle and shown while it is parked. A fake Traccar and a small made-up map."""
import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

import app.api.routes as routes
from app.models import Vehicle, VehicleRoad
from app.roads import runner
from app.roads.lookup import RoadMap
from app.traccar.client import TraccarError
from tests.integration.test_records import API, _vehicle, env  # noqa: F401  (shared fixture)

DEV = 7
NOW = datetime.now(timezone.utc).replace(microsecond=0)
M = 1 / 111_320
ROADS = RoadMap.build([("Main Road", [(-17.80, 30.99), (-17.80, 31.05)]), ("Side Street", [(-17.80, 31.01), (-17.79, 31.01)])])


@pytest.fixture(autouse=True)
def small_map(monkeypatch):
    monkeypatch.setattr(runner, "load_roads", lambda: ROADS)
    monkeypatch.setattr(routes, "load_roads", lambda: ROADS)


def fix(at: datetime, lat: float, lon: float, kmh: float = 0, course: float = 0, on: bool = True, dev: int = DEV) -> dict:
    return {"deviceId": dev, "latitude": lat, "longitude": lon, "speed": kmh / 1.852, "course": course, "valid": True,
            "attributes": {"ignition": on}, "fixTime": at.isoformat().replace("+00:00", "Z")}


def along_main(end: datetime, metres: int = 900, parked: bool = True) -> list[dict]:
    """East along Main Road at 36 km/h, then into a yard 60 m off it."""
    n = metres // 50
    rows = [fix(end - timedelta(seconds=5 * (n - i)), -17.80, 31.0 + i * 50 * M / 0.952, 36, 90) for i in range(n)]
    return rows + ([fix(end, -17.80 + 60 * M, 31.0 + n * 50 * M / 0.952, 0, 0, on=False)] if parked else [])


def up_side_street(end: datetime) -> list[dict]:
    rows = [fix(end - timedelta(seconds=5 * (12 - i)), -17.80 + i * 50 * M, 31.01, 36, 0) for i in range(12)]
    return rows + [fix(end, -17.80 + 600 * M, 31.01, 0, 0, on=False)]


class FakeTraccar:
    def __init__(self, rows=(), down=False, status="online"):
        self.rows, self.down, self.status, self.asked = list(rows), down, status, []

    def _t(self, r):
        return datetime.fromisoformat(r["fixTime"].replace("Z", "+00:00"))

    async def devices(self):
        return [{"id": d, "status": self.status, "lastUpdate": NOW.isoformat()} for d in {r["deviceId"] for r in self.rows}]

    async def positions(self, ids):
        if self.down:
            raise TraccarError("Traccar unreachable: ConnectError")
        return [max((r for r in self.rows if r["deviceId"] == d), key=self._t) for d in ids
                if any(r["deviceId"] == d for r in self.rows)]

    async def route(self, ids, start, end):
        self.asked.append((start, end))
        return [r for r in self.rows if r["deviceId"] in ids and start <= self._t(r) <= end]

    async def position_history(self, dev, start, end):
        return await self.route([dev], start, end)

    async def aclose(self):
        pass


def track(S, vid, since: datetime, dev: int = DEV):
    with S() as db:
        v = db.get(Vehicle, uuid.UUID(vid))
        v.traccar_device_id, v.tracker_assigned_at = dev, since
        db.commit()


def update(S, client, now=NOW):
    with S() as db:
        asyncio.run(runner.update_once(db, client, now))


def saved(S, vid):
    with S() as db:
        return db.get(VehicleRoad, uuid.UUID(vid))


def live(c, h, monkeypatch, client):
    monkeypatch.setattr(routes, "TraccarClient", lambda: client)
    r = c.get(f"{API}/fleet/live", headers=h)
    assert r.status_code == 200, r.text
    return r.json()[0]


def test_parked_vehicle_shows_the_road_it_was_driving_on(env, monkeypatch):
    c, S, h = env[0], env[2], env[1]["admin"]
    vid = _vehicle(c, h, "AAA 1")
    track(S, vid, NOW - timedelta(days=5))
    client = FakeTraccar(along_main(NOW - timedelta(minutes=10)))
    update(S, client)
    assert saved(S, vid).name == "Main Road"
    v = live(c, h, monkeypatch, client)
    assert (v["status"], v["road"]) == ("parked", "Main Road")


def test_still_there_days_later_and_nothing_is_read_again(env, monkeypatch):
    c, S, h = env[0], env[2], env[1]["admin"]
    vid = _vehicle(c, h, "AAA 1")
    track(S, vid, NOW - timedelta(days=30))
    client = FakeTraccar(along_main(NOW - timedelta(days=9)))  # found by looking back
    update(S, client)
    assert saved(S, vid).name == "Main Road"
    client.asked.clear()
    update(S, client, NOW + timedelta(minutes=1))
    assert client.asked == []  # no new report: Traccar isn't asked for the history again
    client.rows.append(fix(NOW, -17.80 + 60 * M, 31.0 + 900 * M / 0.952, 0, 0, on=False))
    update(S, client, NOW + timedelta(minutes=2))
    assert live(c, h, monkeypatch, client)["road"] == "Main Road"


def test_next_drive_replaces_it(env):
    c, S, h = env[0], env[2], env[1]["admin"]
    vid = _vehicle(c, h, "AAA 1")
    track(S, vid, NOW - timedelta(days=5))
    client = FakeTraccar(along_main(NOW - timedelta(hours=2)))
    update(S, client, NOW - timedelta(hours=1))
    client.rows += up_side_street(NOW - timedelta(minutes=5))
    update(S, client)
    assert saved(S, vid).name == "Side Street"


def test_moving_vehicle_shows_the_road_it_is_on_now(env, monkeypatch):
    c, S, h = env[0], env[2], env[1]["admin"]
    vid = _vehicle(c, h, "AAA 1")
    track(S, vid, NOW - timedelta(days=5))
    client = FakeTraccar(up_side_street(NOW - timedelta(hours=1)))
    update(S, client)
    client.rows.append(fix(NOW, -17.80, 31.03, 50, 90))  # not saved yet: read straight off the map
    v = live(c, h, monkeypatch, client)
    assert (v["status"], v["road"]) == ("moving", "Main Road")


def test_history_from_before_the_tracker_was_put_on_is_not_used(env, monkeypatch):
    c, S, h = env[0], env[2], env[1]["admin"]
    vid = _vehicle(c, h, "AAA 1")
    client = FakeTraccar(along_main(NOW - timedelta(days=1)) + [fix(NOW, -17.80, 31.02, on=False)])
    track(S, vid, NOW - timedelta(hours=1))
    update(S, client)
    assert saved(S, vid).name is None
    assert live(c, h, monkeypatch, client)["road"] is None


def test_new_tracker_starts_afresh(env, monkeypatch):
    c, S, h = env[0], env[2], env[1]["admin"]
    vid = _vehicle(c, h, "AAA 1")
    track(S, vid, NOW - timedelta(days=5))
    update(S, FakeTraccar(along_main(NOW - timedelta(hours=3))))
    track(S, vid, NOW - timedelta(minutes=30), dev=8)
    client = FakeTraccar([fix(NOW, -17.795, 31.02, on=False, dev=8)])
    assert live(c, h, monkeypatch, client)["road"] is None  # even before the next pass
    update(S, client)
    assert saved(S, vid).name is None and saved(S, vid).device_id == 8


def test_traccar_down_keeps_what_was_saved(env):
    c, S, h = env[0], env[2], env[1]["admin"]
    vid = _vehicle(c, h, "AAA 1")
    track(S, vid, NOW - timedelta(days=5))
    update(S, FakeTraccar(along_main(NOW - timedelta(minutes=10))))
    update(S, FakeTraccar(down=True))
    assert saved(S, vid).name == "Main Road"


def test_driving_on_a_road_without_a_name(env, monkeypatch):
    c, S, h = env[0], env[2], env[1]["admin"]
    vid = _vehicle(c, h, "AAA 1")
    track(S, vid, NOW - timedelta(days=5))
    client = FakeTraccar([fix(NOW, -17.795, 31.02, 50, 0)])
    assert live(c, h, monkeypatch, client)["road"] == "Unnamed road"


def test_outside_the_map_stays_unknown(env, monkeypatch):
    c, S, h = env[0], env[2], env[1]["admin"]
    vid = _vehicle(c, h, "AAA 1")
    track(S, vid, NOW - timedelta(days=5))
    client = FakeTraccar([fix(NOW, -26.2, 28.0, on=False)])
    update(S, client)
    assert live(c, h, monkeypatch, client)["road"] is None


def test_one_row_per_vehicle(env):
    c, S, h = env[0], env[2], env[1]["admin"]
    vid = _vehicle(c, h, "AAA 1")
    track(S, vid, NOW - timedelta(days=5))
    client = FakeTraccar(along_main(NOW - timedelta(minutes=10)))
    for _ in range(3):
        update(S, client)
    with S() as db:
        assert len(db.scalars(select(VehicleRoad)).all()) == 1


def test_the_area_is_shown_with_the_vehicle(env, monkeypatch):
    c, S, h = env[0], env[2], env[1]["admin"]
    track(S, _vehicle(c, h, "AAA 1"), NOW - timedelta(days=5))
    assert live(c, h, monkeypatch, FakeTraccar([fix(NOW, -17.8833, 30.70)]))["area"] == "Norton"
    assert live(c, h, monkeypatch, FakeTraccar([fix(NOW, -26.2, 28.0)]))["area"] is None
