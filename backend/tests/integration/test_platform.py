"""Intrafleet admins (platform routes) and viewing the app as a client. SQLite in memory; Traccar is mocked."""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import two_step
from app.core.security import create_access_token, hash_password, login_throttle
from app.db import get_db
from app.main import app
from app.models import AuditLog, Base, Membership, Organization, Role, User, Vehicle

API = "/api/v1"
OPS_PW = "pw-ops-123456"
SECRET = two_step.new_secret()  # these admins have two-step sign-in; setting it up is tested in test_two_step.py


@pytest.fixture()
def env():
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, expire_on_commit=False)

    def _db():
        with S() as db:
            yield db

    app.dependency_overrides[get_db] = _db
    login_throttle._hits.clear()
    with S() as db:
        a, b = Organization(name="Org A", slug="a"), Organization(name="Org B", slug="b")
        demo = Organization(name="Demo", slug="demo", is_demo=True)
        db.add_all([a, b, demo]); db.flush()
        ca = User(email="admin@a.io", password_hash=hash_password("pw-admin-123"), full_name="Admin A")
        fm = User(email="fm@a.io", password_hash=hash_password("pw-fm-12345"), full_name="FM A")
        vw = User(email="view@a.io", password_hash=hash_password("pw-view-1234"), full_name="Viewer A")
        ops = User(email="ops@intrafleet.io", password_hash=hash_password(OPS_PW), full_name="Ops", is_super_admin=True,
                   mfa_secret=SECRET)
        db.add_all([ca, fm, vw, ops]); db.flush()
        db.add_all([Membership(user_id=ca.id, organization_id=a.id, role=Role.company_admin),
                    Membership(user_id=fm.id, organization_id=a.id, role=Role.fleet_manager),
                    Membership(user_id=vw.id, organization_id=a.id, role=Role.viewer),
                    Vehicle(organization_id=a.id, registration="A1"),
                    Vehicle(organization_id=b.id, registration="B1")])
        db.commit()
        ids = dict(a=a.id, b=b.id, demo=demo.id, ca=ca.id, fm=fm.id, vw=vw.id, ops=ops.id)
    yield TestClient(app), ids, S
    app.dependency_overrides.clear()


def hdr(uid, oid=None, role="super_admin"):
    return {"Authorization": f"Bearer {create_access_token(uid, oid, role)}"}


def client_roles(i):
    """Headers for every non-admin caller: company admin, fleet manager, viewer, signed out."""
    return [hdr(i["ca"], i["a"], "company_admin"), hdr(i["fm"], i["a"], "fleet_manager"),
            hdr(i["vw"], i["a"], "viewer")]


def view(c, i, org):
    r = c.post(f"{API}/platform/view", json={"organization_id": str(org) if org else None}, headers=hdr(i["ops"]))
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ---------- task 2: admin sessions ----------
def test_admin_without_client_is_refused_by_client_routes(env):
    c, i, _ = env
    assert c.get(f"{API}/vehicles", headers=hdr(i["ops"])).status_code == 403


def test_view_as_client_sees_only_that_client(env):
    c, i, _ = env
    assert [v["registration"] for v in c.get(f"{API}/vehicles", headers=view(c, i, i["a"])).json()] == ["A1"]
    assert [v["registration"] for v in c.get(f"{API}/vehicles", headers=view(c, i, i["b"])).json()] == ["B1"]


def test_view_unknown_client_is_404(env):
    c, i, _ = env
    r = c.post(f"{API}/platform/view", json={"organization_id": "00000000-0000-0000-0000-000000000000"},
               headers=hdr(i["ops"]))
    assert r.status_code == 404


def test_refresh_keeps_viewed_client(env):
    c, i, _ = env
    rt = c.post(f"{API}/auth/login", json={"email": "ops@intrafleet.io", "password": OPS_PW, "code": two_step.code_at(
        SECRET, two_step.current_step())}).json()["refresh_token"]
    r = c.post(f"{API}/auth/refresh", json={"refresh_token": rt, "organization_id": str(i["a"])})
    assert r.status_code == 200
    me = c.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["viewing_client"] == {"id": str(i["a"]), "name": "Org A"} and me["is_platform_admin"] is True


def test_client_refresh_cannot_pick_another_client(env):
    c, i, _ = env
    rt = c.post(f"{API}/auth/login", json={"email": "admin@a.io", "password": "pw-admin-123"}).json()["refresh_token"]
    r = c.post(f"{API}/auth/refresh", json={"refresh_token": rt, "organization_id": str(i["b"])})
    me = c.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["organization"] == "Org A" and me["is_platform_admin"] is False


def test_client_roles_cannot_use_platform_view(env):
    c, i, _ = env
    for h in client_roles(i):
        assert c.post(f"{API}/platform/view", json={"organization_id": str(i["b"])}, headers=h).status_code == 403
    assert c.post(f"{API}/platform/view", json={"organization_id": str(i["b"])}).status_code == 401


def test_actions_while_viewing_are_audited_as_admin(env):
    c, i, S = env
    r = c.post(f"{API}/drivers", json={"full_name": "Tendai"}, headers=view(c, i, i["a"]))
    assert r.status_code == 201
    with S() as db:
        row = db.scalars(select(AuditLog).where(AuditLog.action == "driver_create")).one()
    assert row.user_id == i["ops"] and row.organization_id == i["a"] and row.detail.get("as_admin") is True


def test_me_for_admin(env):
    c, i, _ = env
    r = c.get(f"{API}/auth/me", headers=hdr(i["ops"]))
    assert r.status_code == 200
    assert r.json()["is_platform_admin"] is True and r.json()["viewing_client"] is None


# ---------- task 3: clients ----------
def test_clients_list_counts(env):
    c, i, _ = env
    rows = {r["name"]: r for r in c.get(f"{API}/platform/clients", headers=hdr(i["ops"])).json()}
    assert rows["Org A"]["vehicles"] == 1 and rows["Org A"]["users"] == 3
    assert rows["Org B"]["users"] == 0 and rows["Demo"]["is_demo"] is True
    assert list(rows) == sorted(rows)


def test_create_client_returns_working_invite(env):
    c, i, _ = env
    r = c.post(f"{API}/platform/clients", json={"name": "Zim Haulage", "admin_email": "Boss@Zim.co.zw",
                                                "admin_name": "Rudo"}, headers=hdr(i["ops"]))
    assert r.status_code == 201, r.text
    new = r.json()
    assert new["slug"] == "zim-haulage" and new["invite"]["token"]
    acc = c.post(f"{API}/invitations/{new['invite']['token']}/accept", json={"password": "pw-rudo-123456"})
    assert acc.status_code == 200
    h = {"Authorization": f"Bearer {acc.json()['access_token']}"}
    me = c.get(f"{API}/auth/me", headers=h).json()
    assert me["organization"] == "Zim Haulage" and me["role"] == "company_admin"
    assert c.get(f"{API}/vehicles", headers=h).json() == []


def test_client_slug_is_unique(env):
    c, i, _ = env
    slugs = [c.post(f"{API}/platform/clients", json={"name": "Org A", "admin_email": f"x{n}@a.io"},
                    headers=hdr(i["ops"])) for n in range(2)]
    assert [r.status_code for r in slugs] == [201, 201]
    assert len({r.json()["slug"] for r in slugs} | {"a"}) == 3


def test_platform_clients_refused_for_client_roles(env):
    c, i, _ = env
    body = {"name": "X", "admin_email": "x@x.io"}
    for h in client_roles(i):
        assert c.get(f"{API}/platform/clients", headers=h).status_code == 403
        assert c.post(f"{API}/platform/clients", json=body, headers=h).status_code == 403
    assert c.get(f"{API}/platform/clients").status_code == 401


# ---------- task 4: trackers ----------
@pytest.fixture()
def traccar(monkeypatch):
    """An in-memory Traccar with two devices."""
    from app.traccar.client import TraccarClient
    devices = [{"id": 5, "uniqueId": "866107082317872", "name": "Test car 1", "model": "FMC920", "status": "online",
                "lastUpdate": "2026-12-22T08:00:00Z"},
               {"id": 6, "uniqueId": "350612345678901", "name": "Spare", "model": "FMC920", "status": "offline",
                "lastUpdate": None}]
    created = []

    async def all_devices(self):
        return devices

    async def find_device(self, imei):
        return next((d for d in devices if d["uniqueId"] == imei), None)

    async def create_device(self, imei, name, model):
        d = {"id": 100 + len(created), "uniqueId": imei, "name": name, "model": model, "status": "offline",
             "lastUpdate": None}
        devices.append(d); created.append(d)
        return d

    monkeypatch.setattr(TraccarClient, "devices", all_devices)
    monkeypatch.setattr(TraccarClient, "find_device", find_device)
    monkeypatch.setattr(TraccarClient, "create_device", create_device)
    return created


def assign(c, i, device, **body):
    return c.post(f"{API}/platform/trackers/{device}/assign", json={k: str(v) if k.endswith("_id") and v is not None else v
                                                                     for k, v in body.items()}, headers=hdr(i["ops"]))


def test_add_tracker_creates_device_once(env, traccar):
    c, i, _ = env
    r = c.post(f"{API}/platform/trackers", json={"imei": "357000000000001", "model": "FMC920"}, headers=hdr(i["ops"]))
    assert r.status_code == 201 and r.json()["imei"] == "357000000000001" and r.json()["client"] is None
    again = c.post(f"{API}/platform/trackers", json={"imei": "357000000000001"}, headers=hdr(i["ops"]))
    assert again.status_code == 200 and len(traccar) == 1
    assert c.post(f"{API}/platform/trackers", json={"imei": "12345"}, headers=hdr(i["ops"])).status_code == 422


def test_assign_creates_vehicle_in_client(env, traccar):
    c, i, S = env
    r = assign(c, i, 5, organization_id=i["b"], registration="AEH 2879", name="Test car 1")
    assert r.status_code == 200, r.text
    rows = {t["device_id"]: t for t in c.get(f"{API}/platform/trackers", headers=hdr(i["ops"])).json()}
    assert rows[5]["client"]["name"] == "Org B" and rows[5]["vehicle"]["registration"] == "AEH 2879"
    assert rows[6]["client"] is None
    with S() as db:
        v = db.scalars(select(Vehicle).where(Vehicle.traccar_device_id == 5)).one()
    assert v.organization_id == i["b"] and v.tracker_assigned_at is not None


def test_assign_to_existing_vehicle(env, traccar):
    c, i, S = env
    with S() as db:
        a1 = db.scalars(select(Vehicle).where(Vehicle.registration == "A1")).one().id
    assert assign(c, i, 6, organization_id=i["a"], vehicle_id=a1).status_code == 200
    with S() as db:
        assert db.get(Vehicle, a1).traccar_device_id == 6


def test_assign_needs_exactly_one_target(env, traccar):
    c, i, S = env
    with S() as db:
        a1 = db.scalars(select(Vehicle).where(Vehicle.registration == "A1")).one().id
    assert assign(c, i, 6, organization_id=i["a"]).status_code == 422
    assert assign(c, i, 6, organization_id=i["a"], vehicle_id=a1, registration="X").status_code == 422
    with S() as db:
        b1 = db.scalars(select(Vehicle).where(Vehicle.registration == "B1")).one().id
    assert assign(c, i, 6, organization_id=i["a"], vehicle_id=b1).status_code == 404  # B's vehicle, not A's


def test_move_keeps_old_vehicle_without_tracker(env, traccar):
    c, i, S = env
    assign(c, i, 5, organization_id=i["a"], registration="T1")
    assert assign(c, i, 5, organization_id=i["b"], registration="T1").status_code == 200
    a_regs = {v["registration"]: v for v in c.get(f"{API}/vehicles", headers=view(c, i, i["a"])).json()}
    assert a_regs["T1"]["traccar_device_id"] is None
    b_regs = {v["registration"]: v for v in c.get(f"{API}/vehicles", headers=view(c, i, i["b"])).json()}
    assert b_regs["T1"]["traccar_device_id"] == 5
    assert c.post(f"{API}/platform/trackers/5/unassign", headers=hdr(i["ops"])).status_code == 200
    rows = {t["device_id"]: t for t in c.get(f"{API}/platform/trackers", headers=hdr(i["ops"])).json()}
    assert rows[5]["client"] is None


def test_assign_taken_tracker_conflicts(env, traccar):
    c, i, S = env
    with S() as db:
        a1 = db.scalars(select(Vehicle).where(Vehicle.registration == "A1")).one().id
    assign(c, i, 5, organization_id=i["a"], vehicle_id=a1)
    # A1 already holds tracker 5: putting tracker 6 on it too is refused
    assert assign(c, i, 6, organization_id=i["a"], vehicle_id=a1).status_code == 409
    # a registration the client already uses is refused rather than duplicated
    assert assign(c, i, 6, organization_id=i["a"], registration="A1").status_code == 409


def test_assign_refuses_demo_org(env, traccar):
    c, i, _ = env
    assert assign(c, i, 6, organization_id=i["demo"], registration="D1").status_code == 409


def test_assign_unknown_device_is_404(env, traccar):
    c, i, _ = env
    assert assign(c, i, 999, organization_id=i["a"], registration="Z1").status_code == 404


def test_trackers_routes_refused_for_client_roles(env, traccar):
    c, i, _ = env
    for h in client_roles(i):
        assert c.get(f"{API}/platform/trackers", headers=h).status_code == 403
        assert c.post(f"{API}/platform/trackers", json={"imei": "357000000000001"}, headers=h).status_code == 403
        assert c.post(f"{API}/platform/trackers/6/assign", json={"organization_id": str(i["a"]), "registration": "Q"},
                      headers=h).status_code == 403
        assert c.post(f"{API}/platform/trackers/6/unassign", headers=h).status_code == 403


# ---------- task 5: client limits and history start ----------
OLD_FIX = "2020-01-01T08:00:00Z"  # long before any assignment made in a test


def test_deactivate_frees_tracker(env, traccar):
    c, i, S = env
    assign(c, i, 5, organization_id=i["a"], registration="T1")
    vid = next(v["id"] for v in c.get(f"{API}/vehicles", headers=view(c, i, i["a"])).json() if v["registration"] == "T1")
    assert c.delete(f"{API}/vehicles/{vid}", headers=hdr(i["ca"], i["a"], "company_admin")).status_code == 204
    rows = {t["device_id"]: t for t in c.get(f"{API}/platform/trackers", headers=hdr(i["ops"])).json()}
    assert rows[5]["client"] is None
    with S() as db:
        row = db.scalars(select(AuditLog).where(AuditLog.action == "vehicle_deactivate")).one()
    assert row.detail.get("freed_device") == 5


def _fake_positions(monkeypatch, fix_time):
    from app.traccar.client import TraccarClient
    pos = {"deviceId": 5, "latitude": -17.8, "longitude": 31.0, "speed": 0, "course": 0, "valid": True,
           "fixTime": fix_time, "serverTime": fix_time, "attributes": {"ignition": False}}

    async def positions(self, ids=None):
        return [pos]

    async def history(self, device_id, start, end):
        return [pos]

    monkeypatch.setattr(TraccarClient, "positions", positions)
    monkeypatch.setattr(TraccarClient, "position_history", history)


def test_live_hides_position_from_before_assignment(env, traccar, monkeypatch):
    c, i, _ = env
    assign(c, i, 5, organization_id=i["b"], registration="T1")
    _fake_positions(monkeypatch, OLD_FIX)
    row = next(v for v in c.get(f"{API}/fleet/live", headers=view(c, i, i["b"])).json() if v["registration"] == "T1")
    assert row["lat"] is None and row["lon"] is None and row["last_fix"] is None


def test_live_shows_position_after_assignment(env, traccar, monkeypatch):
    c, i, _ = env
    assign(c, i, 5, organization_id=i["b"], registration="T1")
    _fake_positions(monkeypatch, "2099-01-01T08:00:00Z")
    row = next(v for v in c.get(f"{API}/fleet/live", headers=view(c, i, i["b"])).json() if v["registration"] == "T1")
    assert row["lat"] == -17.8


def test_trails_start_at_assignment(env, traccar, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from app.traccar.client import TraccarClient
    c, i, S = env
    assign(c, i, 5, organization_id=i["b"], registration="T1")
    with S() as db:
        v = db.scalars(select(Vehicle).where(Vehicle.traccar_device_id == 5)).one()
        v.tracker_assigned_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        db.commit()
        vid, at = str(v.id), v.tracker_assigned_at
    fmt = lambda dt: dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    asked = []

    async def route(self, ids, start, end):
        asked.append(start)
        return [{"deviceId": 5, "latitude": lat, "longitude": 31.0, "speed": 10, "valid": True, "attributes": {},
                 "fixTime": fmt(t)} for lat, t in ((-17.81, at - timedelta(minutes=5)), (-17.82, at + timedelta(minutes=1)),
                                                   (-17.83, at + timedelta(minutes=2)))]

    monkeypatch.setattr(TraccarClient, "route", route)
    assert c.get(f"{API}/fleet/trails?minutes=30", headers=view(c, i, i["b"])).json() == {
        vid: [[31.0, -17.82], [31.0, -17.83]]}
    assert asked and asked[0] >= at.replace(microsecond=0) - timedelta(seconds=1)


# ---------- task 6: Intrafleet admins ----------
def invite_admin(c, i, email):
    return c.post(f"{API}/platform/admins/invitations", json={"email": email, "full_name": "New Ops"},
                  headers=hdr(i["ops"]))


def test_invite_admin_and_accept(env):
    c, i, _ = env
    r = invite_admin(c, i, "new@intrafleet.io")
    assert r.status_code == 201, r.text
    tok = r.json()["token"]
    seen = c.get(f"{API}/invitations/{tok}").json()
    assert seen["role"] == "intrafleet_admin" and seen["organization"] == "Intrafleet (admin)"
    acc = c.post(f"{API}/invitations/{tok}/accept", json={"password": "pw-newops-1234"})
    assert acc.status_code == 200
    h = {"Authorization": f"Bearer {acc.json()['access_token']}"}
    assert c.get(f"{API}/auth/me", headers=h).json()["is_platform_admin"] is True
    r = c.get(f"{API}/platform/clients", headers=h)  # an admin, but two-step sign-in comes first
    assert (r.status_code, r.json()["detail"]) == (403, "Two-step set-up required")
    admins = c.get(f"{API}/platform/admins", headers=hdr(i["ops"])).json()
    assert {a["email"] for a in admins["admins"]} == {"ops@intrafleet.io", "new@intrafleet.io"}
    assert admins["invitations"] == []
    assert c.post(f"{API}/invitations/{tok}/accept", json={"password": "pw-newops-1234"}).status_code == 404  # single use


def test_admin_invite_refused_for_client_user(env):
    c, i, _ = env
    assert invite_admin(c, i, "admin@a.io").status_code == 409
    assert invite_admin(c, i, "ops@intrafleet.io").status_code == 409  # already an admin


def test_admin_invite_refused_at_accept_for_client_user(env):
    c, i, S = env
    tok = invite_admin(c, i, "late@x.io").json()["token"]
    with S() as db:  # after the invite was sent, this person joined a client
        u = User(email="late@x.io", password_hash=hash_password("pw-late-12345"), full_name="Late")
        db.add(u); db.flush()
        db.add(Membership(user_id=u.id, organization_id=i["b"], role=Role.viewer)); db.commit()
    assert c.post(f"{API}/invitations/{tok}/accept", json={"password": "pw-late-12345"}).status_code == 409
    with S() as db:
        assert db.scalars(select(User).where(User.email == "late@x.io")).one().is_super_admin is False


def test_new_invite_replaces_old_and_can_be_revoked(env):
    c, i, _ = env
    first = invite_admin(c, i, "two@intrafleet.io").json()
    second = invite_admin(c, i, "two@intrafleet.io").json()
    assert c.get(f"{API}/invitations/{first['token']}").status_code == 404
    assert c.delete(f"{API}/platform/admins/invitations/{second['id']}", headers=hdr(i["ops"])).status_code == 204
    assert c.get(f"{API}/invitations/{second['token']}").status_code == 404


def test_cannot_remove_self_or_last_admin(env):
    c, i, S = env
    assert c.delete(f"{API}/platform/admins/{i['ops']}", headers=hdr(i["ops"])).status_code == 409
    with S() as db:
        two = User(email="two@intrafleet.io", password_hash="x", full_name="Two", is_super_admin=True,
                   mfa_secret=SECRET)
        db.add(two); db.commit(); two_id = two.id
    assert c.delete(f"{API}/platform/admins/{two_id}", headers=hdr(i["ops"])).status_code == 204
    # ops is now the last admin: even another admin couldn't remove them, and two has lost access
    assert c.delete(f"{API}/platform/admins/{i['ops']}", headers=hdr(two_id)).status_code == 403


def test_removed_admin_loses_access(env):
    c, i, S = env
    with S() as db:
        two = User(email="two@intrafleet.io", password_hash="x", full_name="Two", is_super_admin=True,
                   mfa_secret=SECRET)
        db.add(two); db.commit(); two_id = two.id
    old = hdr(two_id)
    assert c.get(f"{API}/platform/clients", headers=old).status_code == 200
    c.delete(f"{API}/platform/admins/{two_id}", headers=hdr(i["ops"]))
    assert c.get(f"{API}/platform/clients", headers=old).status_code in (401, 403)


def test_last_admin_rule_counts_only_active_admins(env):
    c, i, S = env
    with S() as db:
        two = User(email="two@intrafleet.io", password_hash="x", full_name="Two", is_super_admin=True,
                   mfa_secret=SECRET)
        gone = User(email="gone@intrafleet.io", password_hash="x", full_name="Gone", is_super_admin=True,
                    is_active=False)
        db.add_all([two, gone]); db.commit(); two_id = two.id
    assert c.delete(f"{API}/platform/admins/{two_id}", headers=hdr(i["ops"])).status_code == 204
    assert c.delete(f"{API}/platform/admins/{i['ops']}", headers=hdr(i["ops"])).status_code == 409


def test_client_admin_cannot_invite_admin(env):
    c, i, _ = env
    ha = hdr(i["ca"], i["a"], "company_admin")
    assert c.post(f"{API}/platform/admins/invitations", json={"email": "x@x.io"}, headers=ha).status_code == 403
    assert c.get(f"{API}/platform/admins", headers=ha).status_code == 403
    assert c.post(f"{API}/team/invitations", json={"email": "x@x.io", "role": "super_admin"},
                  headers=ha).status_code == 422


# ---------- task 7: data for the Assign dialog ----------
def test_client_vehicles_for_admin_only(env):
    c, i, S = env
    with S() as db:
        db.add(Vehicle(organization_id=i["a"], registration="OLD", deleted_at=__import__("datetime").datetime(2026, 1, 1)))
        db.commit()
    r = c.get(f"{API}/platform/clients/{i['a']}/vehicles", headers=hdr(i["ops"]))
    assert r.status_code == 200 and [v["registration"] for v in r.json()] == ["A1"]
    assert r.json()[0]["traccar_device_id"] is None
    assert c.get(f"{API}/platform/clients/00000000-0000-0000-0000-000000000000/vehicles",
                 headers=hdr(i["ops"])).status_code == 404
    for h in client_roles(i):
        assert c.get(f"{API}/platform/clients/{i['a']}/vehicles", headers=h).status_code == 403


# ---------- final review fixes ----------
def test_assign_from_stale_list_does_not_take_tracker(env, traccar):
    c, i, _ = env
    assert assign(c, i, 6, organization_id=i["a"], registration="T1").status_code == 200
    # a second admin, still seeing tracker 6 as unassigned, assigns it elsewhere
    r = assign(c, i, 6, organization_id=i["b"], registration="T2", from_vehicle_id=None)
    assert r.status_code == 409
    rows = {t["device_id"]: t for t in c.get(f"{API}/platform/trackers", headers=hdr(i["ops"])).json()}
    assert rows[6]["client"]["name"] == "Org A"
    # moving it on purpose names the vehicle it's on now
    held = rows[6]["vehicle"]["id"]
    assert assign(c, i, 6, organization_id=i["b"], registration="T2", from_vehicle_id=held).status_code == 200


def test_live_hides_last_report_from_before_assignment(env, traccar, monkeypatch):
    c, i, _ = env
    assign(c, i, 5, organization_id=i["b"], registration="T1")
    _fake_positions(monkeypatch, OLD_FIX)
    traccar_devices = {"id": 5, "uniqueId": "866107082317872", "status": "offline", "lastUpdate": OLD_FIX}
    from app.traccar.client import TraccarClient

    async def devices(self):
        return [traccar_devices]
    monkeypatch.setattr(TraccarClient, "devices", devices)
    row = next(v for v in c.get(f"{API}/fleet/live", headers=view(c, i, i["b"])).json() if v["registration"] == "T1")
    assert row["last_device_update"] is None


# ---------- invitation links are emailed as well as shown ----------
def test_new_client_and_admin_invitations_are_emailed(env, monkeypatch):
    c, i, _ = env
    sent = []
    monkeypatch.setattr("app.api.platform.send_invite", lambda **kw: sent.append(kw) or "sent")
    new = c.post(f"{API}/platform/clients", json={"name": "Zim Haulage", "admin_email": "Boss@Zim.co.zw",
                                                  "admin_name": "Rudo"}, headers=hdr(i["ops"])).json()
    ops = invite_admin(c, i, "new@intrafleet.io").json()
    assert new["invite"]["email_status"] == ops["email_status"] == "sent"
    assert [(m["email"], m["name"], m["organization"], m["token"]) for m in sent] == [
        ("boss@zim.co.zw", "Rudo", "Zim Haulage", new["invite"]["token"]),
        ("new@intrafleet.io", "New Ops", "the Intrafleet admin team", ops["token"])]
