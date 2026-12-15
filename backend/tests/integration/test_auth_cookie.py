"""Staying signed in across reloads: the refresh token travels as an httpOnly cookie.
REQUIRES: pip install -r requirements.txt. Not run in the authoring sandbox (fastapi was unavailable)."""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes import REFRESH_COOKIE
from app.core.security import hash_password
from app.db import get_db
from app.main import app
from app.models import Base, Membership, Organization, Role, User

EMAIL, PW = "cookie@x.io", "pw-C-12345"  # own user, so the shared login throttle can't interfere


@pytest.fixture()
def client():
    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, expire_on_commit=False)

    def _db():
        with S() as db:
            yield db

    app.dependency_overrides[get_db] = _db
    with S() as db:
        org = Organization(name="C", slug="c")
        db.add(org); db.flush()
        u = User(email=EMAIL, password_hash=hash_password(PW), full_name="C")
        db.add(u); db.flush()
        db.add(Membership(user_id=u.id, organization_id=org.id, role=Role.company_admin))
        db.commit()
    yield TestClient(app)
    app.dependency_overrides.clear()


def _login(c):
    r = c.post("/api/v1/auth/login", json={"email": EMAIL, "password": PW})
    assert r.status_code == 200
    return r


def test_login_sets_httponly_cookie_scoped_to_auth(client):
    r = _login(client)
    sc = r.headers["set-cookie"].lower()
    assert f"{REFRESH_COOKIE}=" in sc and "httponly" in sc and "path=/api/v1/auth" in sc and "samesite=lax" in sc


def test_reload_restores_session_from_cookie_only(client):
    _login(client)
    r = client.post("/api/v1/auth/refresh")  # no body: what the browser does after a reload
    assert r.status_code == 200 and r.json()["access_token"]
    me = client.get("/api/v1/vehicles", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.status_code == 200


def test_refresh_rotates_and_old_cookie_stops_working(client):
    _login(client)
    old = client.cookies.get(REFRESH_COOKIE)
    assert client.post("/api/v1/auth/refresh").status_code == 200
    assert client.cookies.get(REFRESH_COOKIE) != old
    stale = TestClient(app)
    stale.cookies.set(REFRESH_COOKIE, old, path="/api/v1/auth")
    assert stale.post("/api/v1/auth/refresh").status_code == 401


def test_logout_revokes_cookie_token(client):
    _login(client)
    token = client.cookies.get(REFRESH_COOKIE)
    assert client.post("/api/v1/auth/logout").status_code == 204
    replay = TestClient(app)
    replay.cookies.set(REFRESH_COOKIE, token, path="/api/v1/auth")
    assert replay.post("/api/v1/auth/refresh").status_code == 401


def test_refresh_without_cookie_is_401(client):
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_me_returns_user_and_organization(client):
    token = _login(client).json()["access_token"]
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert r.json()["email"] == EMAIL and r.json()["organization"] == "C" and r.json()["role"] == "company_admin"
