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
import create_admin  # noqa: E402,F401


def test_upgrade_adds_tracker_assigned_at_once(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:  # a vehicles table from before this change
        c.exec_driver_sql("CREATE TABLE vehicles (id CHAR(32) PRIMARY KEY, registration VARCHAR(32))")
    assert "vehicles.tracker_assigned_at" in upgrade(eng)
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



def test_upgrade_adds_must_change_password(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old_users.db'}")
    with eng.begin() as c:  # a users table from before this change, with one user
        c.exec_driver_sql("CREATE TABLE users (id CHAR(32) PRIMARY KEY, email VARCHAR(254))")
        c.exec_driver_sql("INSERT INTO users VALUES ('a', 'old@x.io')")
    assert "users.must_change_password" in upgrade(eng)
    with eng.connect() as c:  # existing people aren't forced to change anything
        assert c.exec_driver_sql("SELECT must_change_password FROM users").scalar() in (0, False)


def test_create_admin_with_temporary_password(tmp_path, capsys):
    import create_admin
    from app.core.security import verify_password
    eng = create_engine(f"sqlite:///{tmp_path / 'ca.db'}")
    assert create_admin.main(["New.Admin@x.io", "New Admin"], engine=eng) == 0
    temp = capsys.readouterr().out.split("Temporary password:")[1].split()[0]
    with sessionmaker(bind=eng)() as db:
        u = db.query(User).one()
        assert (u.email, u.is_super_admin, u.must_change_password) == ("new.admin@x.io", True, True)
        assert len(temp) >= 12 and verify_password(temp, u.password_hash)
    assert create_admin.main(["new.admin@x.io", "Again"], engine=eng) == 1  # never overwrites someone's account


def test_upgrade_adds_speed_alert_columns(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old_alerts.db'}")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE vehicles (id CHAR(32) PRIMARY KEY, registration VARCHAR(32))")
        c.exec_driver_sql("CREATE TABLE alerts (id CHAR(32) PRIMARY KEY, kind VARCHAR(40))")
        c.exec_driver_sql("INSERT INTO vehicles VALUES ('v', 'AAA')")
    added = set(upgrade(eng))
    assert {"vehicles.speed_limit_kmh", "vehicles.alert_emails", "alerts.top_speed_kmh", "alerts.limit_kmh",
            "alerts.lat", "alerts.lon", "alerts.email_status", "alerts.started_at"} <= added
    with eng.connect() as c:  # existing vehicles: alerts off, no recipients
        assert c.exec_driver_sql("SELECT speed_limit_kmh FROM vehicles").scalar() is None


def test_upgrade_adds_alert_zone_column(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old_zone.db'}")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE alerts (id CHAR(32) PRIMARY KEY, kind VARCHAR(40))")
    assert "alerts.zone_id" in upgrade(eng)


def test_upgrade_adds_tracker_sms_columns(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old_sms.db'}")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE vehicles (id CHAR(32) PRIMARY KEY, registration VARCHAR(20))")
    added = upgrade(eng)
    assert {"vehicles.sms_number", "vehicles.tracker_sms_status", "vehicles.tracker_sms_at"} <= set(added)


def test_upgrade_adds_session_family_column(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old_sessions.db'}")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE refresh_tokens (id CHAR(32) PRIMARY KEY, revoked BOOLEAN)")
    assert upgrade(eng) == ["refresh_tokens.family"]


def test_upgrade_adds_two_step_columns(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old_two_step.db'}")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE users (id CHAR(32) PRIMARY KEY, mfa_secret VARCHAR(64), "
                          "must_change_password BOOLEAN)")
    assert upgrade(eng) == ["users.mfa_pending_secret", "users.mfa_last_step", "users.password_by_link"]


def test_reset_two_step_from_the_server(tmp_path, capsys):
    """The way back in for the only admin, who has nobody to ask."""
    import reset_two_step
    from app.models import RecoveryCode
    eng = create_engine(f"sqlite:///{tmp_path / 'reset.db'}")
    Base.metadata.create_all(eng)
    S = sessionmaker(bind=eng)
    with S() as db:
        u = User(email="Only@x.io", password_hash="x", full_name="Only", is_super_admin=True, mfa_secret="A" * 32)
        db.add(u); db.flush()
        db.add(RecoveryCode(user_id=u.id, code_hash="0" * 64)); db.commit()
    assert reset_two_step.main(["nobody@x.io"], engine=eng) == 1
    assert reset_two_step.main(["only@x.io"], engine=eng) == 0
    with S() as db:
        assert db.query(User).one().mfa_secret is None and db.query(RecoveryCode).count() == 0


def test_upgrade_adds_engine_cutoff_switched_off(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old_engine.db'}")
    with eng.begin() as c:
        c.exec_driver_sql("CREATE TABLE vehicles (id CHAR(32) PRIMARY KEY, registration VARCHAR(20))")
        c.exec_driver_sql("INSERT INTO vehicles VALUES ('v', 'AAA')")
    assert "vehicles.engine_cutoff_fitted" in upgrade(eng)
    with eng.connect() as c:
        assert not c.exec_driver_sql("SELECT engine_cutoff_fitted FROM vehicles").scalar()
