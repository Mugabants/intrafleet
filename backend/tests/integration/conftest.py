"""Shared set-up for the sign-in and session tests: one client user and a function that opens a browser."""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"

from types import SimpleNamespace

import pytest

PASSWORD = "right-Pass-4821"


@pytest.fixture()
def site():
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.core.security import hash_password
    from app.db import get_db
    from app.main import app
    from app.models import Base, Membership, Organization, Role, User

    engine = create_engine("sqlite+pysqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    S = sessionmaker(bind=engine, expire_on_commit=False)

    def _db():
        with S() as db:
            yield db

    app.dependency_overrides[get_db] = _db
    with S() as db:
        org = Organization(name="Site", slug="site")
        user = User(email="owner@x.io", password_hash=hash_password(PASSWORD), full_name="Owner")
        db.add_all([org, user]); db.flush()
        db.add(Membership(user_id=user.id, organization_id=org.id, role=Role.company_admin))
        db.commit()
        user_id = user.id

    def browser(address="10.0.0.1"):
        return TestClient(app, client=(address, 50000))

    def sign_in(c, password=PASSWORD, email="owner@x.io"):
        return c.post("/api/v1/auth/login", json={"email": email, "password": password})

    yield SimpleNamespace(browser=browser, sign_in=sign_in, session=S, user_id=user_id, email="owner@x.io",
                          password=PASSWORD)
    app.dependency_overrides.clear()
