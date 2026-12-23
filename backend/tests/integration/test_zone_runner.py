"""The background zone check: Traccar positions in, leave/return alerts and emails out. A fake Traccar stands in."""
import asyncio
import os
from datetime import datetime, timedelta, timezone

os.environ["ALERTS_ENABLED"] = "false"

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.alerts.runner import check_once
from app.models import Alert, Base, Organization, Vehicle, VehicleZone, Zone, ZoneWatch
from tests.integration.test_speed_runner import DEV, FakeTraccar, Outbox

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)
IN, OUT = (-17.83, 31.05), (-18.30, 31.05)  # Harare centre; ~52 km south


def raw(t, where):
    return {"deviceId": DEV, "latitude": where[0], "longitude": where[1], "speed": 30, "course": 0,
            "fixTime": t.isoformat().replace("+00:00", "Z"), "valid": True, "attributes": {"ignition": True}}


def secs(n):
    return NOW - timedelta(seconds=n)


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, expire_on_commit=False)
    with S() as s:
        org = Organization(name="A", slug="a")
        s.add(org); s.flush()
        v = Vehicle(organization_id=org.id, registration="AEH 2879", name="Test car 1", traccar_device_id=DEV,
                    alert_emails=["boss@x.io", "ops@x.io"])  # no speed limit: zones work on their own
        z = Zone(organization_id=org.id, name="Harare", center_lat=-17.8292, center_lon=31.0522, radius_km=20)
        s.add_all([v, z]); s.flush()
        s.add(VehicleZone(vehicle_id=v.id, zone_id=z.id))
        s.commit()
        yield s


def run(db, rows, now=NOW, outbox=None):
    return asyncio.run(check_once(db, FakeTraccar(rows), now, send=outbox if outbox is not None else Outbox()))


def test_leaving_raises_one_alert_and_emails_everyone(db):
    out = Outbox()
    rows = [raw(secs(80), IN), raw(secs(70), IN), raw(secs(50), OUT), raw(secs(40), OUT), raw(secs(30), OUT)]
    assert run(db, rows, outbox=out) == 1
    a = db.scalars(select(Alert)).one()
    assert (a.kind, a.severity, a.status, a.email_status) == ("zone_exit", "warning", "open", "sent")
    assert a.zone_id == db.scalars(select(Zone)).one().id and a.lat == OUT[0]
    assert "left Harare" in a.description and "AEH 2879" in a.description
    assert out.sent[0][0] == ["boss@x.io", "ops@x.io"] and "left Harare" in out.sent[0][1]


def test_coming_back_raises_second_alert(db):
    run(db, [raw(secs(80), IN), raw(secs(70), IN), raw(secs(50), OUT), raw(secs(40), OUT)])
    later = [raw(NOW + timedelta(seconds=10), IN), raw(NOW + timedelta(seconds=20), IN)]
    assert run(db, later, now=NOW + timedelta(seconds=30)) == 1
    kinds = [a.kind for a in db.scalars(select(Alert).order_by(Alert.started_at))]
    assert kinds == ["zone_exit", "zone_enter"]
    back = db.scalars(select(Alert).where(Alert.kind == "zone_enter")).one()
    assert back.severity == "info" and "back in Harare" in back.description


def test_outside_when_first_checked(db):
    assert run(db, [raw(secs(50), OUT), raw(secs(40), OUT)]) == 1
    a = db.scalars(select(Alert)).one()
    assert a.kind == "zone_exit" and "is outside Harare" in a.description


def test_inside_when_first_checked_is_quiet(db):
    out = Outbox()
    assert run(db, [raw(secs(50), IN), raw(secs(40), IN)], outbox=out) == 0 and out.sent == []
    assert db.scalars(select(ZoneWatch)).one().inside is True


def test_restart_does_not_repeat(db):
    rows = [raw(secs(80), IN), raw(secs(70), IN), raw(secs(50), OUT), raw(secs(40), OUT)]
    run(db, rows)
    assert run(db, rows, now=NOW + timedelta(seconds=30)) == 0
    assert len(db.scalars(select(Alert)).all()) == 1


def test_one_stray_reading_is_ignored(db):
    rows = [raw(secs(80), IN), raw(secs(70), IN), raw(secs(50), OUT), raw(secs(40), IN), raw(secs(30), IN)]
    assert run(db, rows) == 0


def test_unassigned_or_deleted_zone_is_not_checked(db):
    db.query(VehicleZone).delete(); db.commit()
    assert run(db, [raw(secs(50), OUT), raw(secs(40), OUT)]) == 0


def test_old_history_is_not_alerted(db):
    old = [raw(NOW - timedelta(minutes=30), OUT), raw(NOW - timedelta(minutes=29), OUT)]
    assert run(db, old) == 0
