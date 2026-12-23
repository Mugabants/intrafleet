"""Per-vehicle speed alert settings and the alerts list. SQLite in memory; Traccar is not contacted."""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"
os.environ["ALERTS_ENABLED"] = "false"

from tests.integration.test_records import API, _vehicle, env  # noqa: F401  (shared fixture)


def _set(c, h, vid, limit=80, emails=("Boss@Example.com", "ops@example.com")):
    return c.put(f"{API}/vehicles/{vid}/speed-alert", json={"speed_limit_kmh": limit, "alert_emails": list(emails)}, headers=h)


def test_admin_sets_speed_alert(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"])
    r = _set(c, h["admin"], vid)
    assert r.status_code == 200, r.text
    assert r.json()["speed_limit_kmh"] == 80 and r.json()["alert_emails"] == ["boss@example.com", "ops@example.com"]
    listed = c.get(f"{API}/vehicles", headers=h["viewer"]).json()[0]
    assert listed["speed_limit_kmh"] == 80 and listed["alert_emails"] == ["boss@example.com", "ops@example.com"]
    off = c.put(f"{API}/vehicles/{vid}/speed-alert", json={"speed_limit_kmh": None, "alert_emails": []}, headers=h["admin"])
    assert off.status_code == 200 and off.json()["speed_limit_kmh"] is None


def test_manager_cannot_set_speed_alert(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"])
    assert _set(c, h["fm"], vid).status_code == 403
    assert _set(c, h["viewer"], vid).status_code == 403


def test_speed_alert_validation(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"])
    assert _set(c, h["admin"], vid, limit=5).status_code == 422
    assert _set(c, h["admin"], vid, limit=300).status_code == 422
    assert _set(c, h["admin"], vid, emails=[f"p{i}@x.io" for i in range(11)]).status_code == 422
    assert _set(c, h["admin"], vid, emails=["not-an-email"]).status_code == 422


def test_speed_alert_other_org_vehicle_404(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"])
    assert _set(c, h["other"], vid).status_code == 404


def _alert(S, vid, minutes_ago, status="open"):
    import uuid
    from datetime import datetime, timedelta, timezone

    from app.models import Alert, Vehicle
    with S() as db:
        v = db.get(Vehicle, uuid.UUID(vid))
        at = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
        a = Alert(organization_id=v.organization_id, vehicle_id=v.id, kind="speeding", severity="warning", status=status,
                  description=f"{v.registration} reached 97 km/h", dedupe_key=f"t{minutes_ago}", started_at=at,
                  top_speed_kmh=97, limit_kmh=80, lat=-17.8, lon=31.0, email_status="sent", created_at=at)
        db.add(a); db.commit()
        return str(a.id)


def test_list_alerts_newest_first(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    old, new = _alert(S, vid, 30), _alert(S, vid, 5)
    _alert(S, vid, 60, status="acknowledged")
    r = c.get(f"{API}/alerts", headers=h["viewer"])
    assert r.status_code == 200 and [a["id"] for a in r.json()] == [new, old]
    first = r.json()[0]
    assert first["registration"] == "AAA 111" and first["top_speed_kmh"] == 97 and first["email_status"] == "sent"
    assert len(c.get(f"{API}/alerts?status=all", headers=h["viewer"]).json()) == 3


def test_viewer_can_mark_seen(env):
    c, h, S = env
    a = _alert(S, _vehicle(c, h["admin"]), 5)
    assert c.post(f"{API}/alerts/{a}/seen", headers=h["viewer"]).status_code == 204
    assert c.get(f"{API}/alerts", headers=h["viewer"]).json() == []
    assert c.get(f"{API}/alerts?status=all", headers=h["viewer"]).json()[0]["status"] == "acknowledged"


def test_alert_from_other_org_404(env):
    c, h, S = env
    a = _alert(S, _vehicle(c, h["admin"]), 5)
    assert c.post(f"{API}/alerts/{a}/seen", headers=h["other"]).status_code == 404
    assert c.get(f"{API}/alerts", headers=h["other"]).json() == []
    assert c.get(f"{API}/alerts/count", headers=h["other"]).json() == {"open": 0}


def test_count_open(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    _alert(S, vid, 5); _alert(S, vid, 6); _alert(S, vid, 7, status="acknowledged")
    assert c.get(f"{API}/alerts/count", headers=h["viewer"]).json() == {"open": 2}


def test_alert_times_are_marked_utc(env):
    c, h, S = env
    _alert(S, _vehicle(c, h["admin"]), 5)
    a = c.get(f"{API}/alerts", headers=h["viewer"]).json()[0]
    assert a["started_at"].endswith("+00:00") and a["created_at"].endswith("+00:00")


def test_turning_limit_back_on_starts_fresh(env):
    import uuid
    from datetime import datetime, timezone

    from app.models import SpeedWatch
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    with S() as db:  # where the check got to before the limit was cleared
        db.add(SpeedWatch(vehicle_id=uuid.UUID(vid), checked_until=datetime(2026, 1, 1, tzinfo=timezone.utc), over_streak=1))
        db.commit()
    assert _set(c, h["admin"], vid, limit=80).status_code == 200
    with S() as db:  # no catching up on driving from while alerts were off
        assert db.get(SpeedWatch, uuid.UUID(vid)) is None
