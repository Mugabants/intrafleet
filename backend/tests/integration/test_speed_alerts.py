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
