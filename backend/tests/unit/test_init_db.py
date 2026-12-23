"""Schema upgrade for existing databases, and the first-admin script."""
import os

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production-0123456789")

import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from app.init_db import upgrade
from app.models import Base, User

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import make_admin  # noqa: E402


def test_upgrade_adds_tracker_assigned_at_once(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:  # a vehicles table from before this change
        c.exec_driver_sql("CREATE TABLE vehicles (id CHAR(32) PRIMARY KEY, registration VARCHAR(32))")
    assert upgrade(eng) == ["vehicles.tracker_assigned_at"]
    assert upgrade(eng) == []
    assert "tracker_assigned_at" in {c["name"] for c in inspect(eng).get_columns("vehicles")}


def test_upgrade_without_vehicles_table_does_nothing(tmp_path):
    assert upgrade(create_engine(f"sqlite:///{tmp_path / 'empty.db'}")) == []


def test_make_admin_sets_flag(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'app.db'}")
    Base.metadata.create_all(eng)
    S = sessionmaker(bind=eng)
    with S() as db:
        db.add(User(email="Owner@x.io", password_hash="x", full_name="Owner"))
        db.commit()
    assert make_admin.main(["owner@x.io"], engine=eng) == 0
    # an email with no account gets a one-time admin invite link instead (a fresh server has no users)
    with S() as db:
        assert db.query(User).one().is_super_admin is True


def test_added_timestamp_keeps_time_zone_on_postgres():
    from sqlalchemy.dialects import postgresql, sqlite

    from app.init_db import column_sql
    assert column_sql("TIMESTAMPTZ", postgresql.dialect()) == "TIMESTAMP WITH TIME ZONE"
    assert column_sql("TIMESTAMPTZ", sqlite.dialect()) == "TIMESTAMP"


def test_make_admin_invites_unknown_email(tmp_path, capsys, monkeypatch):
    from app.core.security import hash_refresh
    from app.models import PlatformInvitation
    monkeypatch.setenv("APP_DOMAIN", "app.example.com")
    eng = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    assert make_admin.main(["New@x.io"], engine=eng) == 0
    out = capsys.readouterr().out
    link = next(w for w in out.split() if w.startswith("https://app.example.com/invite/"))
    token = link.rsplit("/", 1)[1]
    with sessionmaker(bind=eng)() as db:
        inv = db.query(PlatformInvitation).one()
        assert inv.email == "new@x.io" and inv.token_hash == hash_refresh(token) and inv.accepted_at is None

