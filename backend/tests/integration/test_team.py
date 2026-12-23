"""Team management and invitations. SQLite in memory."""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password, login_throttle
from app.db import get_db
from app.main import app
from app.models import AuditLog, Base, Invitation, Membership, Organization, Role, User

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
    login_throttle._hits.clear()
    with S() as db:
        a, b = Organization(name="Org A", slug="a"), Organization(name="Org B", slug="b")
        db.add_all([a, b]); db.flush()
        admin = User(email="admin@a.io", password_hash=hash_password("pw-admin-123"), full_name="Admin A")
        fm = User(email="fm@a.io", password_hash=hash_password("pw-fm-12345"), full_name="FM A")
        other = User(email="boss@b.io", password_hash=hash_password("pw-boss-12345"), full_name="Boss B")
        db.add_all([admin, fm, other]); db.flush()
        db.add_all([Membership(user_id=admin.id, organization_id=a.id, role=Role.company_admin),
                    Membership(user_id=fm.id, organization_id=a.id, role=Role.fleet_manager),
                    Membership(user_id=other.id, organization_id=b.id, role=Role.company_admin)])
        db.commit()
        ids = dict(a=a.id, b=b.id, admin=admin.id, fm=fm.id, other=other.id)
        h = {"admin": {"Authorization": f"Bearer {create_access_token(admin.id, a.id, 'company_admin')}"},
             "fm": {"Authorization": f"Bearer {create_access_token(fm.id, a.id, 'fleet_manager')}"},
             "other": {"Authorization": f"Bearer {create_access_token(other.id, b.id, 'company_admin')}"}}
    yield TestClient(app), h, ids, S
    app.dependency_overrides.clear()


def _invite(c, h, email="new@a.io", role="viewer", name="New Person"):
    r = c.post(f"{API}/team/invitations", json={"email": email, "role": role, "full_name": name}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_only_admins_manage_the_team(env):
    c, h, _, _ = env
    assert c.get(f"{API}/team", headers=h["fm"]).status_code == 403
    assert c.post(f"{API}/team/invitations", json={"email": "x@a.io"}, headers=h["fm"]).status_code == 403
    team = c.get(f"{API}/team", headers=h["admin"]).json()
    assert sorted(m["email"] for m in team["members"]) == ["admin@a.io", "fm@a.io"]
    assert [m["is_you"] for m in team["members"] if m["email"] == "admin@a.io"] == [True]


def test_new_person_accepts_and_is_signed_in(env):
    c, h, ids, S = env
    inv = _invite(c, h["admin"], role="fleet_manager")
    info = c.get(f"{API}/invitations/{inv['token']}").json()
    assert info == {"organization": "Org A", "email": "new@a.io", "full_name": "New Person", "role": "fleet_manager",
                    "account_exists": False}
    assert c.post(f"{API}/invitations/{inv['token']}/accept", json={"password": "short"}).status_code == 422
    r = c.post(f"{API}/invitations/{inv['token']}/accept", json={"password": "a-long-password-1"})
    assert r.status_code == 200 and "if_refresh" in r.cookies
    me = c.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["organization"] == "Org A" and me["role"] == "fleet_manager" and me["full_name"] == "New Person"
    # single use
    assert c.get(f"{API}/invitations/{inv['token']}").status_code == 404
    assert c.post(f"{API}/auth/login", json={"email": "new@a.io", "password": "a-long-password-1"}).status_code == 200
    with S() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "invite_accept")) is not None


def test_existing_account_joins_with_its_password(env):
    c, h, ids, _ = env
    inv = _invite(c, h["admin"], email="BOSS@b.io", role="viewer")
    assert c.get(f"{API}/invitations/{inv['token']}").json()["account_exists"] is True
    assert c.post(f"{API}/invitations/{inv['token']}/accept", json={"password": "wrong"}).status_code == 401
    r = c.post(f"{API}/invitations/{inv['token']}/accept", json={"password": "pw-boss-12345"})
    assert r.status_code == 200
    emails = [m["email"] for m in c.get(f"{API}/team", headers=h["admin"]).json()["members"]]
    assert "boss@b.io" in emails


def test_members_cannot_be_invited_twice_and_reinvite_replaces_link(env):
    c, h, _, _ = env
    assert c.post(f"{API}/team/invitations", json={"email": "fm@a.io"}, headers=h["admin"]).status_code == 409
    first = _invite(c, h["admin"])
    second = _invite(c, h["admin"])
    assert c.get(f"{API}/invitations/{first['token']}").status_code == 404
    assert c.get(f"{API}/invitations/{second['token']}").status_code == 200
    assert len(c.get(f"{API}/team", headers=h["admin"]).json()["invitations"]) == 1


def test_revoked_and_expired_links_fail(env):
    c, h, _, S = env
    inv = _invite(c, h["admin"])
    assert c.delete(f"{API}/team/invitations/{inv['id']}", headers=h["other"]).status_code == 404  # other org
    assert c.delete(f"{API}/team/invitations/{inv['id']}", headers=h["admin"]).status_code == 204
    assert c.post(f"{API}/invitations/{inv['token']}/accept", json={"password": "a-long-password-1"}).status_code == 404
    inv2 = _invite(c, h["admin"], email="late@a.io")
    with S() as db:
        row = db.get(Invitation, __import__("uuid").UUID(inv2["id"]))
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
    assert c.get(f"{API}/invitations/{inv2['token']}").status_code == 404
    assert c.get(f"{API}/invitations/not-a-real-token").status_code == 404


def test_role_change_and_removal_rules(env):
    c, h, ids, _ = env
    assert c.patch(f"{API}/team/members/{ids['admin']}", json={"role": "viewer"}, headers=h["admin"]).status_code == 409
    assert c.delete(f"{API}/team/members/{ids['admin']}", headers=h["admin"]).status_code == 409
    assert c.patch(f"{API}/team/members/{ids['fm']}", json={"role": "super_admin"}, headers=h["admin"]).status_code == 422
    assert c.patch(f"{API}/team/members/{ids['other']}", json={"role": "viewer"}, headers=h["admin"]).status_code == 404
    assert c.patch(f"{API}/team/members/{ids['fm']}", json={"role": "viewer"}, headers=h["admin"]).status_code == 200
    assert c.post(f"{API}/drivers", json={"full_name": "x"}, headers=h["fm"]).status_code == 403  # now a viewer
    assert c.delete(f"{API}/team/members/{ids['fm']}", headers=h["admin"]).status_code == 204
    assert c.get(f"{API}/vehicles", headers=h["fm"]).status_code == 403  # access ends at once


def test_pending_invite_says_when_the_person_already_has_an_account(env):
    c, h, _, _ = env
    _invite(c, h["admin"], email="BOSS@b.io", role="viewer")   # has an account (in another client)
    _invite(c, h["admin"], email="brand-new@a.io", role="viewer")
    invites = {i["email"].lower(): i for i in c.get(f"{API}/team", headers=h["admin"]).json()["invitations"]}
    assert invites["boss@b.io"]["has_account"] is True
    assert invites["brand-new@a.io"]["has_account"] is False


# ---------- the link is emailed as well as shown ----------
def test_invitation_is_emailed_and_the_link_still_returned(env, monkeypatch):
    c, h, _, _ = env
    sent = []
    monkeypatch.setattr("app.api.team.send_invite", lambda **kw: sent.append(kw) or "sent")
    inv = _invite(c, h["admin"])
    assert inv["email_status"] == "sent"
    assert [(m["email"], m["name"], m["organization"], m["token"]) for m in sent] == [
        ("new@a.io", "New Person", "Org A", inv["token"])]
    assert c.get(f"{API}/invitations/{inv['token']}").status_code == 200


def test_invitation_works_without_email_set_up(env):
    c, h, _, _ = env
    inv = _invite(c, h["admin"])
    assert inv["email_status"] == "not_configured"
    assert c.get(f"{API}/invitations/{inv['token']}").status_code == 200


def test_refused_invitation_sends_nothing(env, monkeypatch):
    c, h, _, _ = env
    sent = []
    monkeypatch.setattr("app.api.team.send_invite", lambda **kw: sent.append(kw) or "sent")
    assert c.post(f"{API}/team/invitations", json={"email": "fm@a.io"}, headers=h["admin"]).status_code == 409
    assert sent == []
