"""Tenant isolation + RBAC API tests. REQUIRES: pip install -r requirements.txt (not run in the authoring
sandbox: fastapi/sqlalchemy/httpx were unavailable and installs were blocked). Uses SQLite in-memory.
Traccar is not contacted by these tests."""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.db import get_db
from app.main import app
from app.models import Base, Membership, Organization, Role, User, Vehicle


@pytest.fixture()
def env():
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, expire_on_commit=False)
    app.dependency_overrides[get_db] = lambda: (yield from _session(S))
    with S() as db:
        a, b = Organization(name="A", slug="a"), Organization(name="B", slug="b")
        db.add_all([a, b]); db.flush()
        ua = User(email="a@x.io", password_hash=hash_password("pw-A-12345"), full_name="A")
        ub = User(email="b@x.io", password_hash=hash_password("pw-B-12345"), full_name="B")
        uv = User(email="v@x.io", password_hash=hash_password("pw-V-12345"), full_name="V")
        db.add_all([ua, ub, uv]); db.flush()
        db.add_all([Membership(user_id=ua.id, organization_id=a.id, role=Role.company_admin),
                    Membership(user_id=ub.id, organization_id=b.id, role=Role.company_admin),
                    Membership(user_id=uv.id, organization_id=a.id, role=Role.viewer)])
        db.commit()
        ids = dict(a=a.id, b=b.id, ua=ua.id, ub=ub.id, uv=uv.id)
    yield TestClient(app), ids
    app.dependency_overrides.clear()


def _session(S):
    with S() as db:
        yield db


def hdr(uid, oid, role):
    return {"Authorization": f"Bearer {create_access_token(uid, oid, role)}"}


def test_org_b_cannot_see_or_delete_org_a_vehicle(env):
    c, i = env
    ha, hb = hdr(i["ua"], i["a"], "company_admin"), hdr(i["ub"], i["b"], "company_admin")
    r = c.post("/api/v1/vehicles", json={"registration": "ABC123"}, headers=ha)
    assert r.status_code == 201
    vid = r.json()["id"]
    assert c.get("/api/v1/vehicles", headers=hb).json() == []
    assert c.delete(f"/api/v1/vehicles/{vid}", headers=hb).status_code == 404  # no existence leak
    assert len(c.get("/api/v1/vehicles", headers=ha).json()) == 1


def test_clients_cannot_claim_trackers(env):
    """Tracker ids are small sequential numbers: a client admin must not be able to link one themselves."""
    c, i = env
    ha, hb = hdr(i["ua"], i["a"], "company_admin"), hdr(i["ub"], i["b"], "company_admin")
    assert c.post("/api/v1/vehicles", json={"registration": "A1", "traccar_device_id": 5}, headers=ha).status_code == 403
    assert c.post("/api/v1/vehicles", json={"registration": "B1", "traccar_device_id": 5}, headers=hb).status_code == 403
    assert c.get("/api/v1/vehicles", headers=ha).json() == []


def test_client_cannot_set_tracker_on_update(env):
    c, i = env
    ha = hdr(i["ua"], i["a"], "company_admin")
    vid = c.post("/api/v1/vehicles", json={"registration": "A1"}, headers=ha).json()["id"]
    assert c.patch(f"/api/v1/vehicles/{vid}", json={"traccar_device_id": 5}, headers=ha).status_code == 403
    assert c.get("/api/v1/vehicles", headers=ha).json()[0]["traccar_device_id"] is None


def test_viewer_cannot_write(env):
    c, i = env
    hv = hdr(i["uv"], i["a"], "viewer")
    assert c.post("/api/v1/vehicles", json={"registration": "X"}, headers=hv).status_code == 403
    assert c.get("/api/v1/vehicles", headers=hv).status_code == 200


def test_token_for_wrong_org_is_rejected(env):
    c, i = env
    # user A forging a token that names org B has no membership there
    h = hdr(i["ua"], i["b"], "company_admin")
    assert c.get("/api/v1/vehicles", headers=h).status_code == 403


def test_unauthenticated_rejected(env):
    c, _ = env
    assert c.get("/api/v1/vehicles").status_code == 401


def test_login_rate_limited(env):
    c, _ = env
    for _ in range(5):
        assert c.post("/api/v1/auth/login", json={"email": "a@x.io", "password": "wrong"}).status_code == 401
    assert c.post("/api/v1/auth/login", json={"email": "a@x.io", "password": "pw-A-12345"}).status_code == 429


def test_trails_only_cover_own_vehicles(env, monkeypatch):
    from app.traccar.client import TraccarClient
    c, i = env
    ha, hb = hdr(i["ua"], i["a"], "company_admin"), hdr(i["ub"], i["b"], "company_admin")
    db = next(app.dependency_overrides[get_db]())  # trackers are linked by Intrafleet admins, not client routes
    v = Vehicle(organization_id=i["a"], registration="A1", traccar_device_id=5)
    db.add(v); db.commit()
    vid = str(v.id)
    asked = []

    async def route(self, ids, start, end):
        asked.append(ids)
        # device 6 is someone else's: it must be dropped even if Traccar returned it
        return [{"deviceId": d, "latitude": lat, "longitude": 31.0, "speed": 10, "valid": True, "attributes": {},
                 "fixTime": f"2026-12-21T18:00:0{n}Z"} for d in (5, 6) for n, lat in enumerate((-17.82, -17.83))]

    monkeypatch.setattr(TraccarClient, "route", route)
    assert c.get("/api/v1/fleet/trails", headers=ha).json() == {vid: [[31.0, -17.82], [31.0, -17.83]]}
    assert asked == [[5]]
    assert c.get("/api/v1/fleet/trails", headers=hb).json() == {}
    assert c.get("/api/v1/fleet/trails").status_code == 401
