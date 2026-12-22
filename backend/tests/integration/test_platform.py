"""Intrafleet admins (platform routes) and viewing the app as a client. SQLite in memory; Traccar is mocked."""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password, login_throttle
from app.db import get_db
from app.main import app
from app.models import AuditLog, Base, Membership, Organization, Role, User, Vehicle

API = "/api/v1"
OPS_PW = "pw-ops-123456"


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
        ops = User(email="ops@intrafleet.io", password_hash=hash_password(OPS_PW), full_name="Ops", is_super_admin=True)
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
    rt = c.post(f"{API}/auth/login", json={"email": "ops@intrafleet.io", "password": OPS_PW}).json()["refresh_token"]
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
