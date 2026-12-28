"""Distance and speed per day, the report built from them, and the replay. A fake Traccar stands in."""
import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone

os.environ["ALERTS_ENABLED"] = "false"

import pytest
from sqlalchemy import select

from app.models import DriverAssignment, Vehicle, VehicleDay
from app.traccar.client import TraccarClient, TraccarError
from app.usage.runner import update_once
from tests.integration.test_records import API, _driver, _vehicle, env  # noqa: F401  (shared fixture)

DEV = 7
TODAY = (datetime.now(timezone.utc) + timedelta(hours=2)).date()  # in Harare, where the test client is
NOW = datetime(TODAY.year, TODAY.month, TODAY.day, 15, tzinfo=timezone.utc)  # 17:00 there


def drive(start: datetime, minutes: int, kmh: float, dev: int = DEV, top: float | None = None,
          from_km: float = 0) -> list[dict]:
    """Due north at a steady speed; from_km sets off where an earlier drive stopped."""
    rows = []
    for s in range(0, minutes * 60 + 1, 10):
        speed = top if top and s == 60 else kmh
        rows.append({"deviceId": dev, "latitude": -17.8 + (from_km * 1000 + kmh / 3.6 * s) / 111_320, "longitude": 31.0,
                     "speed": speed / 1.852, "course": 0, "valid": True, "attributes": {"ignition": True},
                     "fixTime": (start + timedelta(seconds=s)).isoformat().replace("+00:00", "Z")})
    return rows


class FakeTraccar:
    def __init__(self, rows=(), down=False):
        self.rows, self.down, self.calls = list(rows), down, []

    async def route(self, ids, start, end):
        self.calls.append((ids[0], start, end))
        if self.down:
            raise TraccarError("Traccar unreachable: ConnectError")
        t = lambda r: datetime.fromisoformat(r["fixTime"].replace("Z", "+00:00"))  # noqa: E731
        return [r for r in self.rows if r["deviceId"] in ids and start <= t(r) <= end]

    async def aclose(self):
        pass


def track(S, vid: str, days_ago: int = 25, dev: int = DEV) -> None:
    """Put tracker `dev` on a vehicle, `days_ago` days back."""
    with S() as db:
        v = db.get(Vehicle, uuid.UUID(vid))
        v.traccar_device_id, v.tracker_assigned_at = dev, NOW - timedelta(days=days_ago)
        db.commit()


def update(S, client, now=NOW):
    with S() as db:
        asyncio.run(update_once(db, client, now))


def assigned(S, vid: str, did: str, start: datetime, end: datetime | None) -> None:
    with S() as db:
        v = db.get(Vehicle, uuid.UUID(vid))
        db.add(DriverAssignment(organization_id=v.organization_id, vehicle_id=v.id, driver_id=uuid.UUID(did),
                                started_at=start, ended_at=end))
        db.commit()


def usage(c, h, query=""):
    r = c.get(f"{API}/usage{query}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def ago(days: int, hour: int = 8) -> datetime:
    return NOW.replace(hour=hour) - timedelta(days=days)


def test_periods_add_up_only_their_own_days(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid, days_ago=55)
    rows = [r for days, minutes in ((0, 10), (3, 20), (10, 30), (20, 40), (50, 60)) for r in drive(ago(days), minutes, 60)]
    for i in range(2):  # 55 days take two passes
        update(S, FakeTraccar(rows), NOW + timedelta(minutes=2 * i))
    for query, km in (("?days=1", 10), ("?days=7", 30), ("?days=14", 60), ("?days=30", 100), ("", 160)):
        got = usage(c, h["viewer"], query)
        assert got["distance_km"] == pytest.approx(km, abs=0.5), query
        assert got["vehicles"][0]["distance_km"] == pytest.approx(km, abs=0.5), query
    custom = usage(c, h["viewer"], f"?start={TODAY - timedelta(days=21)}&end={TODAY - timedelta(days=9)}")
    assert custom["distance_km"] == pytest.approx(70, abs=0.5)
    assert [d["day"] for d in custom["days"]] == [str(TODAY - timedelta(days=20)), str(TODAY - timedelta(days=10))]


def test_vehicle_max_speed_with_when(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    update(S, FakeTraccar(drive(ago(0), 10, 60, top=88) + drive(ago(3), 10, 60, top=120)))
    today, week = (usage(c, h["viewer"], q)["vehicles"][0] for q in ("?days=1", "?days=7"))
    assert today["top_speed_kmh"] == pytest.approx(88) and week["top_speed_kmh"] == pytest.approx(120)
    assert datetime.fromisoformat(week["top_speed_at"]) == ago(3) + timedelta(seconds=60)


def test_driver_average_speed_follows_who_had_the_vehicle(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    slow, fast = _driver(c, h["fm"], "Slow"), _driver(c, h["fm"], "Fast")
    assigned(S, vid, slow, ago(2, 0), ago(0, 10))
    assigned(S, vid, fast, ago(0, 10), None)
    # both drove today: the day is split between them. Three days ago nobody was assigned.
    update(S, FakeTraccar(drive(ago(0, 8), 30, 40) + drive(ago(0, 12), 30, 80, from_km=20) + drive(ago(3), 30, 100)))
    got = usage(c, h["viewer"], "?days=7")
    by = {d["name"]: d for d in got["drivers"]}
    assert by["Slow"]["average_speed_kmh"] == pytest.approx(40, abs=1) and by["Slow"]["distance_km"] == pytest.approx(20, abs=0.3)
    assert by["Fast"]["average_speed_kmh"] == pytest.approx(80, abs=1) and by["Fast"]["top_speed_kmh"] == pytest.approx(80)
    assert got["unassigned_km"] == pytest.approx(50, abs=0.5)
    assert got["distance_km"] == pytest.approx(110, abs=1)


def test_drivers_and_vehicles_without_driving_are_listed_empty(env):
    c, h, S = env
    _vehicle(c, h["admin"]); _driver(c, h["fm"])
    got = usage(c, h["viewer"])
    v, d = got["vehicles"][0], got["drivers"][0]
    assert (v["distance_km"], v["top_speed_kmh"], v["has_tracker"]) == (0, None, False)
    assert (d["distance_km"], d["average_speed_kmh"]) == (0, None)
    assert got["updated_at"] is None


def test_updating_again_never_counts_twice_and_picks_up_late_reports(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    rows = drive(ago(0), 10, 60) + drive(ago(2), 10, 60)
    update(S, FakeTraccar(rows))
    update(S, FakeTraccar(rows), NOW + timedelta(minutes=2))
    assert usage(c, h["viewer"])["distance_km"] == pytest.approx(20, abs=0.3)
    # the tracker was out of coverage two days ago and sends that afternoon's drive now
    update(S, FakeTraccar(rows + drive(ago(2, 13), 10, 60, from_km=10)), NOW + timedelta(hours=2))
    assert usage(c, h["viewer"])["distance_km"] == pytest.approx(30, abs=0.4)


def test_after_the_first_pass_only_today_is_read_again(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    update(S, FakeTraccar())
    second = FakeTraccar()
    update(S, second, NOW + timedelta(minutes=2))
    assert len(second.calls) == 1 and second.calls[0][1].date() >= TODAY - timedelta(days=1)


def test_long_history_is_caught_up_over_several_passes(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid, days_ago=100)
    rows = drive(ago(95), 10, 60) + drive(ago(0), 10, 60)
    first = FakeTraccar(rows)
    update(S, first)
    assert len(first.calls) <= 40  # one vehicle's long history doesn't hold up everyone else's figures
    for i in range(1, 5):
        update(S, FakeTraccar(rows), NOW + timedelta(minutes=2 * i))
    assert usage(c, h["viewer"])["distance_km"] == pytest.approx(20, abs=0.3)
    last = FakeTraccar(rows)
    update(S, last, NOW + timedelta(minutes=12))
    assert len(last.calls) == 1


def test_tracker_down_keeps_what_was_recorded(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    update(S, FakeTraccar(drive(ago(0), 10, 60)))
    update(S, FakeTraccar(down=True), NOW + timedelta(minutes=2))
    got = usage(c, h["viewer"])
    assert got["distance_km"] == pytest.approx(10, abs=0.2)
    assert datetime.fromisoformat(got["updated_at"]) == NOW  # honest about how old the figures are


def test_history_from_before_the_tracker_was_put_on_is_left_out(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid, days_ago=2)
    update(S, FakeTraccar(drive(ago(5), 10, 60) + drive(ago(1), 10, 60)))
    assert usage(c, h["viewer"])["distance_km"] == pytest.approx(10, abs=0.2)


def test_changing_tracker_keeps_the_same_days_distance(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    update(S, FakeTraccar(drive(ago(0, 6), 10, 60)))
    with S() as db:  # at 09:00 the vehicle gets another tracker
        v = db.get(Vehicle, uuid.UUID(vid))
        v.traccar_device_id, v.tracker_assigned_at = 8, ago(0, 9)
        db.commit()
    update(S, FakeTraccar(drive(ago(0, 6), 10, 60) + drive(ago(0, 11), 10, 60, dev=8)), NOW + timedelta(minutes=2))
    assert usage(c, h["viewer"])["distance_km"] == pytest.approx(20, abs=0.3)


def test_removed_vehicle_still_counts_in_the_total(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    update(S, FakeTraccar(drive(ago(0), 10, 60)))
    assert c.delete(f"{API}/vehicles/{vid}", headers=h["admin"]).status_code == 204
    got = usage(c, h["viewer"])
    assert got["distance_km"] == pytest.approx(10, abs=0.2) and got["vehicles"][0]["removed"] is True


def test_day_follows_the_clients_time_zone(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    # 22:30 UTC is already half past midnight the next day in Harare
    update(S, FakeTraccar(drive(ago(3, 22) + timedelta(minutes=30), 10, 60)))
    with S() as db:
        assert db.scalars(select(VehicleDay)).one().day == TODAY - timedelta(days=2)


def test_one_client_never_sees_anothers(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    update(S, FakeTraccar(drive(ago(0), 10, 60)))
    got = usage(c, h["other"])
    assert got["distance_km"] == 0 and got["vehicles"] == [] and got["days"] == []
    assert c.get(f"{API}/vehicles/{vid}/replay", headers=h["other"]).status_code == 404
    assert c.get(f"{API}/usage").status_code == 401 and c.get(f"{API}/vehicles/{vid}/replay").status_code == 401


def test_bad_periods_are_refused(env):
    c, h, _ = env
    for q in ("?days=0", "?start=2026-02-01&end=2026-01-01", "?start=2026-02-01", "?start=nope&end=2026-01-01"):
        assert c.get(f"{API}/usage{q}", headers=h["viewer"]).status_code == 422, q


def replay_from(monkeypatch, fake):
    async def route(self, ids, start, end):
        return await fake.route(ids, start, end)
    monkeypatch.setattr(TraccarClient, "route", route)


def test_replay_opens_on_the_last_day_driven(env, monkeypatch):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    fake = FakeTraccar(drive(ago(4), 10, 50) + drive(ago(2, 6), 10, 60) + drive(ago(2, 9), 20, 40, top=70))
    update(S, fake)
    replay_from(monkeypatch, fake)
    got = c.get(f"{API}/vehicles/{vid}/replay", headers=h["viewer"]).json()
    assert got["day"] == str(TODAY - timedelta(days=2))
    assert got["driven_days"] == [str(TODAY - timedelta(days=4)), str(TODAY - timedelta(days=2))]
    first, last = got["drives"]
    assert last["distance_km"] == pytest.approx(13.3, abs=0.2) and last["top_speed_kmh"] == pytest.approx(70)
    assert last["average_speed_kmh"] == pytest.approx(40, abs=1)
    assert datetime.fromisoformat(last["start"]) == ago(2, 9)
    lon, lat, speed, at, course = last["points"][0]
    assert (lon, lat, course) == (31.0, -17.8, 0) and at == int(ago(2, 9).timestamp()) and speed == pytest.approx(40, abs=0.1)


def test_replay_of_a_chosen_day(env, monkeypatch):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid, days_ago=6)
    fake = FakeTraccar(drive(ago(4), 10, 50) + drive(ago(9), 10, 50))
    replay_from(monkeypatch, fake)
    day = lambda n: c.get(f"{API}/vehicles/{vid}/replay?day={TODAY - timedelta(days=n)}", headers=h["viewer"]).json()  # noqa: E731
    assert len(day(4)["drives"]) == 1 and day(3)["drives"] == []
    assert day(9)["drives"] == []  # before this vehicle had the tracker
    assert all(ids == DEV and start >= NOW - timedelta(days=6) for ids, start, _ in fake.calls)


def test_replay_without_a_tracker_or_with_traccar_down(env, monkeypatch):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    got = c.get(f"{API}/vehicles/{vid}/replay", headers=h["viewer"]).json()
    assert got["drives"] == [] and got["has_tracker"] is False
    track(S, vid)
    replay_from(monkeypatch, FakeTraccar(down=True))
    assert c.get(f"{API}/vehicles/{vid}/replay", headers=h["viewer"]).status_code == 502


def test_a_finished_day_is_worked_out_once(env, monkeypatch):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    fake = FakeTraccar(drive(ago(2), 10, 50) + drive(ago(3), 10, 60))
    replay_from(monkeypatch, fake)
    url = f"{API}/vehicles/{vid}/replay?day="
    first = c.get(f"{url}{TODAY - timedelta(days=2)}", headers=h["viewer"])
    again = c.get(f"{url}{TODAY - timedelta(days=2)}", headers=h["admin"])
    assert len(first.json()["drives"]) == 1 and again.json() == first.json()
    assert again.headers["content-type"] == "application/json"
    assert len(fake.calls) == 1
    other_day = c.get(f"{url}{TODAY - timedelta(days=3)}", headers=h["viewer"]).json()
    assert len(fake.calls) == 2 and other_day["drives"] != first.json()["drives"]
    assert c.get(f"{url}{TODAY - timedelta(days=2)}", headers=h["other"]).status_code == 404  # still another client's


def test_today_is_always_worked_out_afresh(env, monkeypatch):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    fake = FakeTraccar()
    replay_from(monkeypatch, fake)
    for _ in range(2):
        assert c.get(f"{API}/vehicles/{vid}/replay?day={TODAY}", headers=h["viewer"]).status_code == 200
    assert len(fake.calls) == 2


def test_positions_sent_late_reach_the_replay_within_the_hour(env, monkeypatch):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    fake = FakeTraccar(drive(ago(2), 10, 50))
    replay_from(monkeypatch, fake)
    clock = [1000.0]
    monkeypatch.setattr("app.usage.saved.monotonic", lambda: clock[0])
    count = lambda: len(c.get(f"{API}/vehicles/{vid}/replay?day={TODAY - timedelta(days=2)}", headers=h["viewer"]).json()["drives"])  # noqa: E731
    assert count() == 1
    fake.rows += drive(ago(2, 3), 10, 50)
    clock[0] += 3599
    assert count() == 1
    clock[0] += 1
    assert count() == 2


def test_a_failed_replay_is_not_kept(env, monkeypatch):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    track(S, vid)
    fake = FakeTraccar(drive(ago(2), 10, 50), down=True)
    replay_from(monkeypatch, fake)
    url = f"{API}/vehicles/{vid}/replay?day={TODAY - timedelta(days=2)}"
    assert c.get(url, headers=h["viewer"]).status_code == 502
    fake.down = False
    assert len(c.get(url, headers=h["viewer"]).json()["drives"]) == 1
