"""The background speed check: Traccar positions in, alerts and emails out. A fake Traccar client stands in."""
import asyncio
import os
from datetime import datetime, timedelta, timezone

os.environ["ALERTS_ENABLED"] = "false"

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.alerts.runner import check_once
from app.models import Alert, Base, Organization, SpeedWatch, Vehicle
from app.traccar.client import TraccarError

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)
DEV = 7


def raw(t: datetime, kmh: float) -> dict:
    return {"deviceId": DEV, "latitude": -17.83, "longitude": 31.05, "speed": kmh / 1.852, "course": 0,
            "fixTime": t.isoformat().replace("+00:00", "Z"), "valid": True, "attributes": {"ignition": True}}


class FakeTraccar:
    def __init__(self, rows=None, down=False):
        self.rows, self.down, self.calls = rows or [], down, []

    async def route(self, ids, start, end):
        self.calls.append((ids, start, end))
        if self.down:
            raise TraccarError("Traccar unreachable: ConnectError")
        return [r for r in self.rows if start <= datetime.fromisoformat(r["fixTime"].replace("Z", "+00:00")) <= end]


class Outbox:
    def __init__(self, status="sent"):
        self.sent, self.status = [], status

    async def __call__(self, to, subject, body):
        self.sent.append((to, subject, body))
        return self.status


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, expire_on_commit=False)
    with S() as s:
        org = Organization(name="A", slug="a")
        s.add(org); s.flush()
        s.add(Vehicle(organization_id=org.id, registration="AEH 2879", name="Test car 1", traccar_device_id=DEV,
                      speed_limit_kmh=80, alert_emails=["boss@x.io"]))
        s.commit()
        yield s


def run(db, client, now=NOW, outbox=None):
    return asyncio.run(check_once(db, client, now, send=outbox or Outbox()))


def secs(n):
    return NOW - timedelta(seconds=n)


def test_episode_creates_one_alert_and_one_email(db):
    out = Outbox()
    rows = [raw(secs(60), 70), raw(secs(50), 92), raw(secs(40), 97), raw(secs(30), 95)]
    assert run(db, FakeTraccar(rows), outbox=out) == 1
    a = db.scalars(select(Alert)).one()
    assert (a.kind, a.severity, a.status, a.limit_kmh, a.email_status) == ("speeding", "warning", "open", 80, "sent")
    assert round(a.top_speed_kmh) == 97 and "AEH 2879" in a.description
    assert len(out.sent) == 1 and out.sent[0][0] == ["boss@x.io"] and "AEH 2879" in out.sent[0][1]
    assert "/dashboard/alerts" in out.sent[0][2]


def test_restart_mid_episode_no_duplicate(db):
    out = Outbox()
    rows = [raw(secs(60), 92), raw(secs(50), 95)]
    run(db, FakeTraccar(rows), outbox=out)
    later = rows + [raw(NOW + timedelta(seconds=5), 110), raw(NOW + timedelta(seconds=15), 100)]
    assert run(db, FakeTraccar(later), now=NOW + timedelta(seconds=30), outbox=out) == 0
    a = db.scalars(select(Alert)).one()
    assert round(a.top_speed_kmh) == 110 and len(out.sent) == 1


def test_traccar_down_keeps_state(db):
    run(db, FakeTraccar([raw(secs(60), 92)]))  # one over reading: streak 1
    before = db.get(SpeedWatch, db.scalars(select(Vehicle)).one().id)
    streak, until = before.over_streak, before.checked_until
    assert run(db, FakeTraccar(down=True), now=NOW + timedelta(seconds=30)) == 0
    after = db.get(SpeedWatch, before.vehicle_id)
    assert (after.over_streak, after.checked_until) == (streak, until) and streak == 1


def test_first_check_starts_two_minutes_back(db):
    fake = FakeTraccar([])
    run(db, fake)
    assert fake.calls[0][0] == [DEV] and fake.calls[0][1] == NOW - timedelta(minutes=2) and fake.calls[0][2] == NOW


def test_cleared_limit_closes_episode(db):
    run(db, FakeTraccar([raw(secs(60), 92), raw(secs(50), 95)]))
    v = db.scalars(select(Vehicle)).one()
    assert db.get(SpeedWatch, v.id).open_alert_id is not None
    v.speed_limit_kmh = None
    db.commit()
    out = Outbox()
    run(db, FakeTraccar([raw(secs(10), 120), raw(secs(5), 125)]), now=NOW + timedelta(seconds=30), outbox=out)
    assert db.get(SpeedWatch, v.id).open_alert_id is None and out.sent == [] and len(db.scalars(select(Alert)).all()) == 1


def test_email_status_recorded(db):
    run(db, FakeTraccar([raw(secs(60), 92), raw(secs(50), 95)]), outbox=Outbox("not_configured"))
    assert db.scalars(select(Alert)).one().email_status == "not_configured"


def test_positions_before_tracker_assigned_are_ignored(db):
    v = db.scalars(select(Vehicle)).one()
    v.tracker_assigned_at = secs(20)
    db.commit()
    assert run(db, FakeTraccar([raw(secs(60), 92), raw(secs(50), 95), raw(secs(10), 70)])) == 0


def _lifespan_started(monkeypatch, **settings) -> bool:
    from fastapi.testclient import TestClient

    import app.main as main
    from app.core.config import Settings
    started = []

    async def fake_run_forever():
        started.append(True)

    monkeypatch.setattr(main, "run_forever", fake_run_forever)
    monkeypatch.setattr(main, "get_settings", lambda: Settings(**settings))
    with TestClient(main.app):
        pass
    return bool(started)


def test_backend_starts_speed_check(monkeypatch):
    assert _lifespan_started(monkeypatch, alerts_enabled=True, demo_mode=False)


def test_speed_check_off_when_disabled_or_demo(monkeypatch):
    assert not _lifespan_started(monkeypatch, alerts_enabled=False, demo_mode=False)
    assert not _lifespan_started(monkeypatch, alerts_enabled=True, demo_mode=True)


def test_one_vehicle_error_does_not_stop_others(db):
    org_id = db.scalars(select(Vehicle)).one().organization_id
    db.add(Vehicle(organization_id=org_id, registration="ZZZ 999", traccar_device_id=8, speed_limit_kmh=80, alert_emails=[]))
    db.commit()

    class Flaky(FakeTraccar):
        async def route(self, ids, start, end):
            if ids == [DEV]:
                raise ValueError("Traccar sent something that isn't JSON")
            rows = [dict(raw(secs(60), 92), deviceId=8), dict(raw(secs(50), 95), deviceId=8)]
            return rows

    assert run(db, Flaky()) == 1
    assert db.scalars(select(Alert)).one().description.startswith("ZZZ 999")
