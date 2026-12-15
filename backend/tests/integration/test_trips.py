"""Trips: planning, starting, finishing, validation and tenancy. SQLite in memory."""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db import get_db
from app.main import app
from app.models import AuditLog, Base, Membership, Organization, Role, User

API = "/api/v1"


@pytest.fixture()
def env():
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, expire_on_commit=False)

    def _db():
        with S() as db:
            yield db

    app.dependency_overrides[get_db] = _db
    with S() as db:
        a, b = Organization(name="A", slug="a"), Organization(name="B", slug="b")
        db.add_all([a, b]); db.flush()
        users = {k: User(email=f"{k}@x.io", password_hash=hash_password("pw-12345678"), full_name=k)
                 for k in ("admin", "fm", "viewer", "other")}
        db.add_all(users.values()); db.flush()
        db.add_all([Membership(user_id=users["admin"].id, organization_id=a.id, role=Role.company_admin),
                    Membership(user_id=users["fm"].id, organization_id=a.id, role=Role.fleet_manager),
                    Membership(user_id=users["viewer"].id, organization_id=a.id, role=Role.viewer),
                    Membership(user_id=users["other"].id, organization_id=b.id, role=Role.company_admin)])
        db.commit()
        h = {k: {"Authorization": f"Bearer {create_access_token(u.id, (b if k == 'other' else a).id, r)}"}
             for (k, u), r in zip(users.items(), ("company_admin", "fleet_manager", "viewer", "company_admin"))}
    yield TestClient(app), h, S
    app.dependency_overrides.clear()


def _vehicle(c, h, reg="AAA 111", **kw):
    r = c.post(f"{API}/vehicles", json={"registration": reg, **kw}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _driver(c, h, name="Tendai Moyo", **kw):
    r = c.post(f"{API}/drivers", json={"full_name": name, **kw}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


from datetime import datetime, timedelta, timezone


def _iso(dt):
    return dt.isoformat()


NOW = datetime.now(timezone.utc).replace(microsecond=0)


def _trip(c, h, vehicle, **kw):
    body = {"vehicle_id": vehicle, "origin": "Harare depot", "destination": "Bulawayo", "stops": 5,
            "planned_departure": _iso(NOW - timedelta(hours=3)), "planned_arrival": _iso(NOW - timedelta(hours=1)), **kw}
    r = c.post(f"{API}/trips", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_plan_start_finish_updates_odometer(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"], odometer_km=1000)
    d = _driver(c, h["fm"])
    t = _trip(c, h["fm"], v, driver_id=d, planned_distance_km=430)
    assert t["status"] == "scheduled" and t["driver_name"] == "Tendai Moyo" and t["actual_departure"] is None
    assert t["planned_departure"].endswith("+00:00")
    s = c.post(f"{API}/trips/{t['id']}/start", json={}, headers=h["fm"]).json()
    assert s["status"] == "in_progress" and s["start_odometer_km"] == 1000 and s["actual_departure"]
    assert c.post(f"{API}/trips/{t['id']}/start", json={}, headers=h["fm"]).status_code == 409
    f = c.post(f"{API}/trips/{t['id']}/finish", json={"odometer_km": 1440, "delivered": 4, "failed": 1}, headers=h["fm"])
    assert f.status_code == 200, f.text
    f = f.json()
    assert f["status"] == "completed" and f["distance_km"] == 440 and f["delivered"] == 4
    veh = [x for x in c.get(f"{API}/vehicles", headers=h["admin"]).json() if x["id"] == v][0]
    assert veh["odometer_km"] == 1440
    assert c.post(f"{API}/trips/{t['id']}/cancel", headers=h["fm"]).status_code == 409


def test_trip_rules(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"])
    bad = {"vehicle_id": v, "origin": "A", "destination": "B"}
    r = c.post(f"{API}/trips", json={**bad, "planned_departure": _iso(NOW), "planned_arrival": _iso(NOW - timedelta(hours=1))}, headers=h["fm"])
    assert r.status_code == 422
    t = _trip(c, h["fm"], v)
    assert c.post(f"{API}/trips/{t['id']}/finish", json={"delivered": 5, "failed": 1}, headers=h["fm"]).status_code == 422
    future = _iso(NOW + timedelta(hours=2))
    assert c.post(f"{API}/trips/{t['id']}/start", json={"at": future}, headers=h["fm"]).status_code == 422
    assert c.post(f"{API}/trips/{t['id']}/start", json={"odometer_km": 500}, headers=h["fm"]).status_code == 200
    assert c.post(f"{API}/trips/{t['id']}/finish", json={"odometer_km": 400}, headers=h["fm"]).status_code == 422
    # one trip at a time per vehicle
    t2 = _trip(c, h["fm"], v)
    assert c.post(f"{API}/trips/{t2['id']}/start", json={}, headers=h["fm"]).status_code == 409
    assert c.post(f"{API}/trips/{t2['id']}/cancel", headers=h["fm"]).json()["status"] == "cancelled"
    # a past trip can be logged in one go
    done = _trip(c, h["fm"], v, status="completed", actual_departure=_iso(NOW - timedelta(days=1, hours=3)),
                 actual_arrival=_iso(NOW - timedelta(days=1)), delivered=5, failed=0)
    assert done["status"] == "completed"
    # back to scheduled clears actual times
    r = c.patch(f"{API}/trips/{done['id']}", json={"status": "scheduled"}, headers=h["fm"]).json()
    assert r["actual_departure"] is None and r["actual_arrival"] is None
    assert c.patch(f"{API}/trips/{done['id']}", json={"origin": ""}, headers=h["fm"]).status_code == 422


def test_trip_roles_tenancy_and_filters(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"])
    other_v = _vehicle(c, h["other"], reg="ZZZ 999")
    other_d = _driver(c, h["other"], name="Elsewhere")
    assert c.post(f"{API}/trips", json={"vehicle_id": v, "origin": "A", "destination": "B", "planned_departure": _iso(NOW),
                                        "planned_arrival": _iso(NOW + timedelta(hours=1))}, headers=h["viewer"]).status_code == 403
    assert c.post(f"{API}/trips", json={"vehicle_id": other_v, "origin": "A", "destination": "B", "planned_departure": _iso(NOW),
                                        "planned_arrival": _iso(NOW + timedelta(hours=1))}, headers=h["fm"]).status_code == 404
    t = _trip(c, h["fm"], v)
    assert c.patch(f"{API}/trips/{t['id']}", json={"driver_id": other_d}, headers=h["fm"]).status_code == 404
    assert c.get(f"{API}/trips", headers=h["other"]).json() == []
    assert c.delete(f"{API}/trips/{t['id']}", headers=h["other"]).status_code == 404
    old = _trip(c, h["fm"], v, planned_departure=_iso(NOW - timedelta(days=10)), planned_arrival=_iso(NOW - timedelta(days=10) + timedelta(hours=2)))
    recent = c.get(f"{API}/trips", params={"start": _iso(NOW - timedelta(days=2))}, headers=h["viewer"]).json()
    assert [x["id"] for x in recent] == [t["id"]]
    assert len(c.get(f"{API}/trips", headers=h["viewer"]).json()) == 2
    assert c.delete(f"{API}/trips/{old['id']}", headers=h["fm"]).status_code == 204


def test_finish_in_same_minute_as_start(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"])
    t = _trip(c, h["fm"], v)
    started = c.post(f"{API}/trips/{t['id']}/start", json={}, headers=h["fm"]).json()
    minute = datetime.fromisoformat(started["actual_departure"]).replace(second=0, microsecond=0)
    r = c.post(f"{API}/trips/{t['id']}/finish", json={"at": _iso(minute)}, headers=h["fm"])
    assert r.status_code == 200, r.text
    assert r.json()["actual_arrival"] == started["actual_departure"]
    t2 = _trip(c, h["fm"], v)
    c.post(f"{API}/trips/{t2['id']}/start", json={}, headers=h["fm"])
    early = _iso(minute - timedelta(minutes=2))
    assert c.post(f"{API}/trips/{t2['id']}/finish", json={"at": early}, headers=h["fm"]).status_code == 422
