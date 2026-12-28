"""Accounts made with a temporary password must choose their own before using the app."""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db import get_db
from app.main import app
from app.models import Base, Membership, Organization, Role, User

TEMP, NEW = "temp-Pass-4821", "my-own-Pass-9137"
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
        org, people = Organization(name="Org", slug="org"), [
            User(email="fresh@x.io", password_hash=hash_password(TEMP), full_name="Fresh",
                 must_change_password=True),
            User(email="settled@x.io", password_hash=hash_password(TEMP), full_name="Settled"),
        ]
        db.add_all([org, *people]); db.flush()
        db.add_all([Membership(user_id=u.id, organization_id=org.id, role=Role.viewer) for u in people])
        db.commit()
    yield TestClient(app), S
    app.dependency_overrides.clear()


def _token(c, email, pw=TEMP):
    r = c.post(f"{API}/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_flagged_user_is_blocked_until_password_changed(env):
    c, _ = env
    h = _token(c, "fresh@x.io")
    me = c.get(f"{API}/auth/me", headers=h)
    assert me.status_code == 200 and me.json()["must_change_password"] is True
    r = c.get(f"{API}/vehicles", headers=h)
    assert r.status_code == 403 and r.json()["detail"] == "Password change required"


def test_change_password_unblocks_and_replaces_temporary_password(env):
    c, S = env
    h = _token(c, "fresh@x.io")
    r = c.post(f"{API}/auth/change-password", headers=h, json={"current_password": TEMP, "new_password": NEW})
    assert r.status_code == 204, r.text
    assert c.get(f"{API}/vehicles", headers=h).status_code == 200
    assert c.get(f"{API}/auth/me", headers=h).json()["must_change_password"] is False
    assert c.post(f"{API}/auth/login", json={"email": "fresh@x.io", "password": TEMP}).status_code == 401
    _token(c, "fresh@x.io", NEW)


@pytest.mark.parametrize("current,new,code", [
    ("wrong-password-00", NEW, 400),   # must know the current password
    (TEMP, TEMP, 400),                 # must actually change it
    (TEMP, "short-1", 422),            # at least 10 characters
])
def test_change_password_rules(env, current, new, code):
    c, _ = env
    h = _token(c, "fresh@x.io")
    r = c.post(f"{API}/auth/change-password", headers=h, json={"current_password": current, "new_password": new})
    assert r.status_code == code, r.text
    assert c.get(f"{API}/vehicles", headers=h).status_code == 403


def test_unflagged_user_is_not_blocked(env):
    c, _ = env
    h = _token(c, "settled@x.io")
    assert c.get(f"{API}/auth/me", headers=h).json()["must_change_password"] is False
    assert c.get(f"{API}/vehicles", headers=h).status_code == 200
