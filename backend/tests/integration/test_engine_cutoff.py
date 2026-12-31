"""Cutting off and restoring a vehicle's engine: who may, when, and what the app says about it. Traccar is faked."""
import os
import uuid
from datetime import datetime, timedelta, timezone

os.environ["ALERTS_ENABLED"] = "false"

import pytest
from sqlalchemy import select, update

import app.api.engine as engine_api
import app.api.routes as routes
from app.models import AuditLog, EngineCommand, Organization, User, Vehicle
from app.traccar.client import TraccarError
from tests.integration.test_platform import SECRET
from tests.integration.test_platform import env as platform_env  # noqa: F401
from tests.integration.test_platform import hdr
from tests.integration.test_records import API, _vehicle, env  # noqa: F401

DEV = 42


def now():
    return datetime.now(timezone.utc)


class Tracker:
    """A fake Traccar with one tracker."""
    def __init__(self):
        self.sent, self.events_, self.error, self.queue_only = [], [], None, False
        self.rows = [self.fix(3), self.fix(70), self.fix(110)]
        self.seen = now()

    @staticmethod
    def fix(ago_s, kmh=0.0, lat=-17.8, dev=DEV):
        t = (now() - timedelta(seconds=ago_s)).isoformat()
        return {"deviceId": dev, "latitude": lat, "longitude": 31.0, "speed": kmh / 1.852, "valid": True,
                "attributes": {}, "fixTime": t, "serverTime": t}

    def reply(self, text, ago_s=-1):
        self.events_.append({"deviceId": DEV, "type": "commandResult", "attributes": {"result": text},
                             "eventTime": (now() - timedelta(seconds=ago_s)).isoformat()})

    async def devices(self):
        return [{"id": DEV, "status": "online", "lastUpdate": self.seen.isoformat()}]

    async def positions(self, ids):
        return self.rows[:1]

    async def position_history(self, dev, start, end):
        return [r for r in self.rows if start <= datetime.fromisoformat(r["fixTime"]) <= end]

    async def events(self, ids, start, end, types=None):
        assert ids == [DEV] and types == ["commandResult"]
        return list(self.events_)

    async def send_command(self, dev, data, queue=True):
        if self.error:
            raise self.error
        self.sent.append((dev, data, queue))
        return "queued" if self.queue_only and queue else "sent"

    async def aclose(self):
        pass


@pytest.fixture()
def tracker(monkeypatch):
    t = Tracker()
    monkeypatch.setattr(engine_api, "TraccarClient", lambda: t)
    monkeypatch.setattr(routes, "TraccarClient", lambda: t)
    return t


def fitted(c, h, S, yes=True, dev=DEV):
    vid = _vehicle(c, h["admin"])
    with S() as db:
        v = db.get(Vehicle, uuid.UUID(vid))
        v.traccar_device_id, v.engine_cutoff_fitted = dev, yes
        v.tracker_assigned_at = now() - timedelta(days=1)
        db.commit()
    return vid


def cut(c, h, vid, who="fm"):
    return c.post(f"{API}/vehicles/{vid}/engine/cut", headers=h[who])


def restore(c, h, vid, who="fm"):
    return c.post(f"{API}/vehicles/{vid}/engine/restore", headers=h[who])


def live(c, h, who="viewer"):
    r = c.get(f"{API}/fleet/live", headers=h[who])
    assert r.status_code == 200, r.text
    return r.json()[0]["engine"]


def later(S, minutes):
    """Move every command back in time."""
    with S() as db:
        for x in db.scalars(select(EngineCommand)):
            x.created_at -= timedelta(minutes=minutes)
        db.commit()


@pytest.mark.parametrize("who", ["admin", "fm"])
def test_cut_off_and_back_on(env, tracker, who):
    c, h, S = env
    vid = fitted(c, h, S)
    assert live(c, h)["state"] == "on"
    r = cut(c, h, vid, who)
    assert r.status_code == 200 and r.json()["state"] == "cutting" and r.json()["by"] == who
    assert tracker.sent == [(DEV, "setdigout 1 0 10", False)]  # never kept for later
    assert live(c, h)["state"] == "cutting"  # not "cut" until the tracker says so
    tracker.reply("DOUT1:1 Timeout:INFINITY")
    assert live(c, h)["state"] == "cut"
    assert restore(c, h, vid, who).json()["state"] == "restoring"
    assert tracker.sent[-1] == (DEV, "setdigout 0", True)
    assert live(c, h)["state"] == "restoring"  # the old "DOUT1:1" isn't an answer to this
    tracker.reply("DOUT1:0 Timeout:INFINITY", ago_s=-2)
    assert live(c, h)["state"] == "on"
    with S() as db:
        assert [a.action for a in db.scalars(select(AuditLog).where(AuditLog.action.like("engine%"))
                                             .order_by(AuditLog.created_at))] == ["engine_cut", "engine_restore"]


def test_viewers_and_other_clients_cannot(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    for act in (cut, restore):
        assert act(c, h, vid, "viewer").status_code == 403
        assert act(c, h, vid, "other").status_code == 404
    assert c.post(f"{API}/vehicles/{vid}/engine/cut").status_code == 401
    assert tracker.sent == []


def test_only_where_a_relay_is_fitted(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S, yes=False)
    assert cut(c, h, vid).status_code == restore(c, h, vid).status_code == 409
    assert live(c, h) is None and tracker.sent == []


def test_refused_while_moving(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    tracker.rows = [tracker.fix(3, 60)]
    r = cut(c, h, vid)
    assert r.status_code == 409 and "moving" in r.json()["detail"]
    tracker.rows = [tracker.fix(3), tracker.fix(60, 50)]
    assert "2 minutes" in cut(c, h, vid).json()["detail"]
    assert tracker.sent == [] and live(c, h)["state"] == "on"
    tracker.rows = [tracker.fix(3, 60)]
    assert restore(c, h, vid).status_code == 200  # turning it back on is never held up


def test_positions_from_before_it_had_this_tracker_do_not_count(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    with S() as db:
        db.get(Vehicle, uuid.UUID(vid)).tracker_assigned_at = now()
        db.commit()
    assert cut(c, h, vid).status_code == 409 and tracker.sent == []


def test_a_tracker_that_is_not_connected(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    tracker.error = TraccarError("Traccar error 400")
    r = cut(c, h, vid)
    assert r.status_code == 409 and "isn't connected" in r.json()["detail"]
    assert live(c, h)["state"] == "on"
    tracker.error, tracker.queue_only = None, True
    assert restore(c, h, vid).json()["state"] == "restore_queued"  # this one may wait for the tracker


def test_no_answer_from_traccar_counts_as_maybe_sent(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    tracker.error = TraccarError("Traccar unreachable: ReadTimeout", maybe_sent=True)
    assert cut(c, h, vid).json()["state"] == "cutting"


def test_no_confirmation_is_said_plainly(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    cut(c, h, vid)
    later(S, 3)
    assert live(c, h)["state"] == "cut_unconfirmed"
    tracker.reply("DOUT1:1 Timeout:INFINITY")
    assert live(c, h)["state"] == "cut"  # a late answer still counts


def test_the_tracker_refuses(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    cut(c, h, vid)
    tracker.reply("DOUT1:Command not executed-NOFIX")
    e = live(c, h)
    assert e["state"] == "on" and "GPS" in e["problem"]


def test_a_refused_restore_leaves_it_cut(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    cut(c, h, vid)
    tracker.reply("DOUT1:1 Timeout:INFINITY")
    live(c, h)
    restore(c, h, vid)
    tracker.reply("DOUT1:SCENARIO", ago_s=-2)
    e = live(c, h)
    assert e["state"] == "cut" and e["problem"]


def test_traccar_failing_to_list_answers_does_not_stop_the_map(env, tracker, monkeypatch):
    c, h, S = env
    vid = fitted(c, h, S)
    cut(c, h, vid)

    async def down(*a, **k):
        raise TraccarError("Traccar error 500")
    monkeypatch.setattr(tracker, "events", down)
    assert live(c, h)["state"] == "cutting"


def test_a_vehicle_cannot_be_removed_while_cut_off(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    cut(c, h, vid)
    r = c.delete(f"{API}/vehicles/{vid}", headers=h["admin"])
    assert r.status_code == 409 and "engine" in r.json()["detail"]
    restore(c, h, vid)
    tracker.reply("DOUT1:0 Timeout:INFINITY", ago_s=-2)
    live(c, h)
    assert c.delete(f"{API}/vehicles/{vid}", headers=h["admin"]).status_code == 204
    with S() as db:
        assert db.get(Vehicle, uuid.UUID(vid)).engine_cutoff_fitted is False


# ---------- Intrafleet admins: marking where a relay is fitted ----------
@pytest.fixture()
def ops(platform_env, tracker):
    c, i, S = platform_env
    with S() as db:
        v = db.scalar(select(Vehicle).where(Vehicle.registration == "A1"))
        v.traccar_device_id, v.tracker_assigned_at = DEV, now() - timedelta(days=1)
        db.commit()
        vid = v.id
    return c, i, S, vid


def mark(c, i, yes, headers=None):
    return c.put(f"{API}/platform/trackers/{DEV}/engine-cutoff", json={"fitted": yes}, headers=headers or hdr(i["ops"]))


def test_only_an_intrafleet_admin_marks_the_relay_as_fitted(ops):
    c, i, S, vid = ops
    for role, who in (("company_admin", "ca"), ("fleet_manager", "fm"), ("viewer", "vw")):
        assert mark(c, i, True, hdr(i[who], i["a"], role)).status_code == 403
    assert mark(c, i, True).json()["engine_cutoff"] is True
    with S() as db:
        assert db.get(Vehicle, vid).engine_cutoff_fitted is True
    # and one viewing the app as that client may use it
    assert c.post(f"{API}/vehicles/{vid}/engine/cut", headers=hdr(i["ops"], i["a"])).status_code == 200


def test_a_tracker_on_no_vehicle_cannot_be_marked(ops):
    c, i, *_ = ops
    r = c.put(f"{API}/platform/trackers/999/engine-cutoff", json={"fitted": True}, headers=hdr(i["ops"]))
    assert r.status_code == 409


def test_the_tracker_stays_put_while_the_engine_is_cut(ops, tracker):
    c, i, S, vid = ops
    mark(c, i, True)
    ops_view = hdr(i["ops"], i["a"])
    c.post(f"{API}/vehicles/{vid}/engine/cut", headers=ops_view)
    un = lambda: c.post(f"{API}/platform/trackers/{DEV}/unassign", headers=hdr(i["ops"]))  # noqa: E731
    assert un().status_code == 409 and mark(c, i, False).status_code == 409
    c.post(f"{API}/vehicles/{vid}/engine/restore", headers=ops_view)
    tracker.reply("DOUT1:0", ago_s=-2)
    c.get(f"{API}/fleet/live", headers=ops_view)
    assert un().status_code == 200
    with S() as db:  # the relay is wired to that tracker, so the next one starts unmarked
        assert db.get(Vehicle, vid).engine_cutoff_fitted is False
