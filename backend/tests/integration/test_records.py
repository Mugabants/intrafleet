"""Admin data entry: drivers, assignments, vehicle edits, fuel, maintenance and expenses.
Uses SQLite in memory; Traccar is not contacted."""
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


def test_driver_crud_and_roles(env):
    c, h, _ = env
    d = _driver(c, h["fm"], licence_number="L-1", licence_expiry="2027-03-01")
    assert c.post(f"{API}/drivers", json={"full_name": "X"}, headers=h["viewer"]).status_code == 403
    r = c.patch(f"{API}/drivers/{d}", json={"phone": "+263 77 000 0000"}, headers=h["admin"])
    assert r.status_code == 200 and r.json()["phone"] == "+263 77 000 0000"
    assert c.patch(f"{API}/drivers/{d}", json={"full_name": None}, headers=h["admin"]).status_code == 422
    listed = c.get(f"{API}/drivers", headers=h["viewer"]).json()
    assert [x["full_name"] for x in listed] == ["Tendai Moyo"]
    assert c.delete(f"{API}/drivers/{d}", headers=h["fm"]).status_code == 204
    assert c.get(f"{API}/drivers", headers=h["admin"]).json() == []


def test_assign_move_and_unassign_keeps_history(env):
    c, h, _ = env
    v1, v2 = _vehicle(c, h["admin"], "V1"), _vehicle(c, h["admin"], "V2")
    d = _driver(c, h["admin"])
    assert c.put(f"{API}/vehicles/{v1}/driver", json={"driver_id": d}, headers=h["fm"]).status_code == 200
    r = c.put(f"{API}/vehicles/{v2}/driver", json={"driver_id": d}, headers=h["fm"])
    assert r.json()["moved_from"] == "V1"  # one vehicle per driver
    vs = {v["registration"]: v for v in c.get(f"{API}/vehicles", headers=h["admin"]).json()}
    assert vs["V1"]["assigned_driver_id"] is None and vs["V2"]["assigned_driver_id"] == d
    assert c.get(f"{API}/drivers", headers=h["admin"]).json()[0]["vehicle_registration"] == "V2"
    assert c.put(f"{API}/vehicles/{v2}/driver", json={"driver_id": None}, headers=h["fm"]).status_code == 200
    hist = c.get(f"{API}/assignments", headers=h["viewer"]).json()
    assert len(hist) == 2 and all(x["ended_at"] for x in hist)


def test_driver_on_leave_hands_vehicle_back_and_cannot_be_assigned(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"])
    d = _driver(c, h["admin"])
    c.put(f"{API}/vehicles/{v}/driver", json={"driver_id": d}, headers=h["admin"])
    c.patch(f"{API}/drivers/{d}", json={"employment_status": "on_leave"}, headers=h["admin"])
    assert c.get(f"{API}/vehicles", headers=h["admin"]).json()[0]["assigned_driver_id"] is None
    assert c.put(f"{API}/vehicles/{v}/driver", json={"driver_id": d}, headers=h["admin"]).status_code == 409


def test_cross_tenant_ids_are_not_found(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"])
    d_other = _driver(c, h["other"], "Other Org Driver")
    v_other = _vehicle(c, h["other"], "B1")
    assert c.put(f"{API}/vehicles/{v}/driver", json={"driver_id": d_other}, headers=h["admin"]).status_code == 404
    assert c.put(f"{API}/vehicles/{v_other}/driver", json={"driver_id": None}, headers=h["admin"]).status_code == 404
    assert c.patch(f"{API}/vehicles/{v_other}", json={"name": "x"}, headers=h["admin"]).status_code == 404
    fuel = {"vehicle_id": v, "driver_id": d_other, "occurred_at": "2026-12-01T08:00:00Z", "litres": 40, "currency": "USD"}
    assert c.post(f"{API}/fuel", json=fuel, headers=h["admin"]).status_code == 404
    assert c.post(f"{API}/maintenance", json={"vehicle_id": v_other, "kind": "service", "description": "x",
                                              "performed_on": "2026-12-01"}, headers=h["admin"]).status_code == 404
    assert c.get(f"{API}/drivers", headers=h["admin"]).json() == []


def test_vehicle_edit_rules(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"], "V1")
    _vehicle(c, h["admin"], "V2")
    r = c.patch(f"{API}/vehicles/{v}", json={"odometer_km": 120500, "insurance_expiry": "2027-06-30"}, headers=h["fm"])
    assert r.status_code == 200 and r.json()["odometer_km"] == 120500
    assert c.patch(f"{API}/vehicles/{v}", json={"registration": "V2"}, headers=h["fm"]).status_code == 409
    assert c.patch(f"{API}/vehicles/{v}", json={"traccar_device_id": 2}, headers=h["fm"]).status_code == 403
    # linking trackers is for Intrafleet admins only, not even the client's own admin
    assert c.patch(f"{API}/vehicles/{v}", json={"traccar_device_id": 2}, headers=h["admin"]).status_code == 403
    assert c.patch(f"{API}/vehicles/{v}", json={"traccar_device_id": None}, headers=h["admin"]).status_code == 403
    assert c.patch(f"{API}/vehicles/{v}", json={"name": "x"}, headers=h["viewer"]).status_code == 403


def test_fuel_log_edit_delete_and_odometer(env):
    c, h, S = env
    v = _vehicle(c, h["admin"])
    d = _driver(c, h["admin"])
    r = c.post(f"{API}/fuel", json={"vehicle_id": v, "driver_id": d, "occurred_at": "2026-12-01T08:00:00Z",
                                    "litres": 50, "price_per_litre": 1.5, "currency": "usd", "odometer_km": 1000},
               headers=h["fm"])
    assert r.status_code == 201 and r.json()["total_cost"] == 75.0
    fid = r.json()["id"]
    rows = c.get(f"{API}/fuel", headers=h["viewer"]).json()
    assert rows[0]["driver_name"] == "Tendai Moyo" and rows[0]["currency"] == "USD"
    r = c.patch(f"{API}/fuel/{fid}", json={"litres": 60}, headers=h["fm"])
    assert r.json()["total_cost"] == 90.0  # recomputed from price per litre
    assert c.patch(f"{API}/fuel/{fid}", json={"litres": None}, headers=h["fm"]).status_code == 422
    assert c.get(f"{API}/vehicles", headers=h["admin"]).json()[0]["odometer_km"] == 1000
    assert c.delete(f"{API}/fuel/{fid}", headers=h["viewer"]).status_code == 403
    assert c.delete(f"{API}/fuel/{fid}", headers=h["fm"]).status_code == 204
    assert c.get(f"{API}/fuel", headers=h["admin"]).json() == []
    with S() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "fuel_delete")).detail["litres"] == 60.0


def test_maintenance_workshop_status_and_odometer(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"], odometer_km=5000)
    r = c.post(f"{API}/maintenance", json={"vehicle_id": v, "kind": "repair", "status": "in_workshop",
                                           "description": "Gearbox", "performed_on": "2026-12-10"}, headers=h["fm"])
    assert r.status_code == 201
    mid = r.json()["id"]
    assert c.get(f"{API}/vehicles", headers=h["admin"]).json()[0]["status"] == "in_workshop"
    r = c.patch(f"{API}/maintenance/{mid}", json={"status": "completed", "cost": 420, "currency": "usd",
                                                  "odometer_km": 5200, "next_due_km": 15200}, headers=h["fm"])
    assert r.status_code == 200 and r.json()["currency"] == "USD"
    veh = c.get(f"{API}/vehicles", headers=h["admin"]).json()[0]
    assert veh["status"] == "active" and veh["odometer_km"] == 5200
    bad = {"vehicle_id": v, "kind": "service", "description": "x", "performed_on": "2026-12-01", "cost": 10}
    assert c.post(f"{API}/maintenance", json=bad, headers=h["fm"]).status_code == 422  # cost needs a currency
    assert c.delete(f"{API}/maintenance/{mid}", headers=h["fm"]).status_code == 204


def test_expenses(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"])
    r = c.post(f"{API}/expenses", json={"vehicle_id": v, "category": "tolls", "amount": 12.5, "currency": "usd",
                                        "incurred_on": "2026-12-02"}, headers=h["fm"])
    assert r.status_code == 201 and r.json()["registration"] == "AAA 111"
    eid = r.json()["id"]
    fleet_wide = c.post(f"{API}/expenses", json={"category": "insurance", "amount": 900, "currency": "USD",
                                                 "incurred_on": "2026-12-01"}, headers=h["admin"])
    assert fleet_wide.status_code == 201 and fleet_wide.json()["vehicle_id"] is None
    assert c.patch(f"{API}/expenses/{eid}", json={"amount": 15}, headers=h["fm"]).json()["amount"] == 15
    assert c.post(f"{API}/expenses", json={"category": "bribes", "amount": 1, "currency": "USD",
                                           "incurred_on": "2026-12-01"}, headers=h["fm"]).status_code == 422
    assert len(c.get(f"{API}/expenses", headers=h["viewer"]).json()) == 2
    assert c.get(f"{API}/expenses", headers=h["other"]).json() == []


def test_deactivating_vehicle_frees_driver(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"])
    d = _driver(c, h["admin"])
    c.put(f"{API}/vehicles/{v}/driver", json={"driver_id": d}, headers=h["admin"])
    assert c.delete(f"{API}/vehicles/{v}", headers=h["admin"]).status_code == 204
    assert c.get(f"{API}/drivers", headers=h["admin"]).json()[0]["vehicle_id"] is None


def test_timestamps_come_back_marked_utc(env):
    c, h, _ = env
    v = _vehicle(c, h["admin"])
    c.post(f"{API}/fuel", json={"vehicle_id": v, "occurred_at": "2026-12-15T21:38:00+02:00", "litres": 10,
                                "currency": "USD"}, headers=h["fm"])
    assert c.get(f"{API}/fuel", headers=h["fm"]).json()[0]["occurred_at"] == "2026-12-15T19:38:00+00:00"
