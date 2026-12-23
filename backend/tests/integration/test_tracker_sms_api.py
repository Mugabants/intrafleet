"""Text number per vehicle, and pushing the text-alert settings to the tracker through Traccar (faked here)."""
import os
import uuid

os.environ["ALERTS_ENABLED"] = "false"

import pytest

from app.models import Vehicle
from app.traccar.client import TraccarClient, TraccarError
from tests.integration.test_records import API, _vehicle, env  # noqa: F401


@pytest.fixture()
def sent(monkeypatch):
    calls = {"cmds": [], "fail": False, "queued": False}

    async def send_command(self, device_id, data):
        if calls["fail"]:
            raise TraccarError("Traccar unreachable: ConnectError")
        calls["cmds"].append((device_id, data))
        return "queued" if calls["queued"] else "sent"
    monkeypatch.setattr(TraccarClient, "send_command", send_command)
    return calls


def _tracked(c, h, S, dev=42):
    vid = _vehicle(c, h["admin"])
    with S() as db:
        db.get(Vehicle, uuid.UUID(vid)).traccar_device_id = dev
        db.commit()
    return vid


def test_text_number_is_stored_in_international_form(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"])
    r = c.put(f"{API}/vehicles/{vid}/speed-alert", json={"speed_limit_kmh": 60, "sms_number": "078 972 7868"},
              headers=h["admin"])
    assert r.status_code == 200 and r.json()["sms_number"] == "+263789727868"
    bad = c.put(f"{API}/vehicles/{vid}/speed-alert", json={"speed_limit_kmh": 60, "sms_number": "123"}, headers=h["admin"])
    assert bad.status_code == 422
    cleared = c.put(f"{API}/vehicles/{vid}/speed-alert", json={"speed_limit_kmh": 60, "sms_number": ""}, headers=h["admin"])
    assert cleared.json()["sms_number"] is None


def test_push_sends_settings_to_the_tracker(env, sent):
    c, h, S = env
    vid = _tracked(c, h, S)
    z = c.post(f"{API}/zones", json={"name": "Harare", "center_lat": -17.8292, "center_lon": 31.0522, "radius_km": 20},
               headers=h["admin"]).json()["id"]
    c.put(f"{API}/vehicles/{vid}/zones", json={"zone_ids": [z]}, headers=h["admin"])
    c.put(f"{API}/vehicles/{vid}/speed-alert", json={"speed_limit_kmh": 60, "sms_number": "0789727868"}, headers=h["admin"])
    r = c.post(f"{API}/vehicles/{vid}/tracker-sms", headers=h["admin"])
    assert r.status_code == 200 and r.json()["tracker_sms_status"] == "sent"
    data = " ".join(d for _, d in sent["cmds"])
    assert {d for d, _ in sent["cmds"]} == {42}
    assert "6000:+263789727868" in data and "11104:60" in data and "20105:20000" in data
    assert c.get(f"{API}/vehicles", headers=h["viewer"]).json()[0]["tracker_sms_status"] == "sent"


def test_push_reports_queued_and_failed(env, sent):
    c, h, S = env
    vid = _tracked(c, h, S)
    sent["queued"] = True
    assert c.post(f"{API}/vehicles/{vid}/tracker-sms", headers=h["admin"]).json()["tracker_sms_status"] == "queued"
    sent["fail"] = True
    assert c.post(f"{API}/vehicles/{vid}/tracker-sms", headers=h["admin"]).json()["tracker_sms_status"] == "failed"


def test_push_needs_admin_and_a_tracker(env, sent):
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    assert c.post(f"{API}/vehicles/{vid}/tracker-sms", headers=h["admin"]).json()["tracker_sms_status"] == "no_tracker"
    assert c.post(f"{API}/vehicles/{vid}/tracker-sms", headers=h["fm"]).status_code == 403
    assert c.post(f"{API}/vehicles/{vid}/tracker-sms", headers=h["other"]).status_code == 404
    assert sent["cmds"] == []
