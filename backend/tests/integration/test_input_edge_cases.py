"""Records typed in awkwardly: repeated or blank names, values too big for the database, records whose vehicle
or driver has since been removed, trips finished before their planned time."""
import os

os.environ["ALERTS_ENABLED"] = "false"

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import Membership, Organization, Role, User, Vehicle
from app.traccar.client import TraccarClient
from tests.integration.test_records import API, _driver, _vehicle, env  # noqa: F401  (shared fixture)

ZONE = {"name": "Harare", "center_lat": -17.8292, "center_lon": 31.0522, "radius_km": 20}


def _vehicles(c, h):
    return {v["registration"]: v for v in c.get(f"{API}/vehicles", headers=h).json()}


# ---------- registrations ----------
@pytest.mark.parametrize("again", ["AFB 1234", " AFB 1234 ", "afb 1234", "AFB  1234"])
def test_a_registration_can_only_be_added_once(env, again):
    c, h, _ = env
    _vehicle(c, h["admin"], "AFB 1234")
    r = c.post(f"{API}/vehicles", json={"registration": again}, headers=h["admin"])
    assert r.status_code == 409 and "already" in r.json()["detail"]
    assert list(_vehicles(c, h["admin"])) == ["AFB 1234"]


def test_two_clients_can_have_the_same_registration(env):
    c, h, _ = env
    _vehicle(c, h["admin"], "AFB 1234")
    _vehicle(c, h["other"], "AFB 1234")


def test_registration_is_tidied_and_cannot_be_blank(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"], "  AFB   1234 ")
    assert list(_vehicles(c, h["admin"])) == ["AFB 1234"]
    assert c.post(f"{API}/vehicles", json={"registration": "   "}, headers=h["admin"]).status_code == 422
    assert c.patch(f"{API}/vehicles/{vid}", json={"registration": "   "}, headers=h["admin"]).status_code == 422


def test_adding_a_removed_registration_brings_the_vehicle_back_with_its_records(env):
    c, h, S = env
    vid = _vehicle(c, h["admin"], "AFB 1234", name="Old name", make="Toyota", odometer_km=5000)
    zone = c.post(f"{API}/zones", json=ZONE, headers=h["admin"]).json()["id"]
    c.put(f"{API}/vehicles/{vid}/zones", json={"zone_ids": [zone]}, headers=h["admin"])
    c.put(f"{API}/vehicles/{vid}/speed-alert", json={"speed_limit_kmh": 60, "alert_emails": ["old@x.io"],
                                                     "sms_number": "0789727868"}, headers=h["admin"])
    c.post(f"{API}/fuel", json={"vehicle_id": vid, "occurred_at": "2026-12-01T08:00:00Z", "litres": 40,
                                "currency": "USD"}, headers=h["fm"])
    assert c.delete(f"{API}/vehicles/{vid}", headers=h["admin"]).status_code == 204
    r = c.post(f"{API}/vehicles", json={"registration": "afb 1234", "name": "New name"}, headers=h["admin"])
    assert r.status_code == 201, r.text
    v = r.json()
    assert (v["id"], v["name"], v["make"], v["odometer_km"], v["status"]) == (vid, "New name", "Toyota", 5000, "active")
    # last time's alerts don't quietly come back on
    assert (v["speed_limit_kmh"], v["alert_emails"], v["sms_number"], v["zone_ids"]) == (None, [], None, [])
    assert len(c.get(f"{API}/fuel?vehicle_id={vid}", headers=h["fm"]).json()) == 1


def test_renaming_to_a_removed_registration_says_what_to_do(env):
    c, h, _ = env
    gone, vid = _vehicle(c, h["admin"], "AFB 1234"), _vehicle(c, h["admin"], "AFC 2345")
    c.delete(f"{API}/vehicles/{gone}", headers=h["admin"])
    r = c.patch(f"{API}/vehicles/{vid}", json={"registration": "AFB 1234"}, headers=h["admin"])
    assert r.status_code == 409 and "removed" in r.json()["detail"]
    _vehicle(c, h["admin"], "AGD 3456")
    r = c.patch(f"{API}/vehicles/{vid}", json={"registration": "agd 3456"}, headers=h["admin"])
    assert r.status_code == 409 and "removed" not in r.json()["detail"]
    assert c.patch(f"{API}/vehicles/{vid}", json={"registration": "afc 2345"}, headers=h["admin"]).status_code == 200


# ---------- values that don't fit ----------
@pytest.mark.parametrize("bad", [{"name": "x" * 121}, {"make": "x" * 61}, {"model": "x" * 61}, {"category": "x" * 41},
                                 {"group_name": "x" * 81}, {"fuel_type": "x" * 21}, {"odometer_km": 1e15},
                                 {"tank_capacity_l": 1e9}, {"baseline_l_per_100km": 1e6}])
def test_vehicle_values_too_big_for_the_database_are_refused(env, bad):
    c, h, _ = env
    assert c.post(f"{API}/vehicles", json={"registration": "V1", **bad}, headers=h["admin"]).status_code == 422
    vid = _vehicle(c, h["admin"], "V2")
    assert c.patch(f"{API}/vehicles/{vid}", json=bad, headers=h["admin"]).status_code == 422


@pytest.mark.parametrize("bad", [{"station": "x" * 121}, {"litres": 1e12}, {"price_per_litre": 1e9},
                                 {"total_cost": 1e14}, {"odometer_km": 1e15}])
def test_fuel_values_too_big_for_the_database_are_refused(env, bad):
    c, h, _ = env
    vid = _vehicle(c, h["admin"])
    body = {"vehicle_id": vid, "occurred_at": "2026-12-01T08:00:00Z", "litres": 40, "currency": "USD"}
    assert c.post(f"{API}/fuel", json={**body, **bad}, headers=h["fm"]).status_code == 422
    fid = c.post(f"{API}/fuel", json=body, headers=h["fm"]).json()["id"]
    assert c.patch(f"{API}/fuel/{fid}", json=bad, headers=h["fm"]).status_code == 422


def test_other_amounts_too_big_for_the_database_are_refused(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"])
    job = {"vehicle_id": vid, "kind": "service", "description": "Oil", "performed_on": "2026-12-01", "currency": "USD"}
    for bad in ({"cost": 1e14}, {"odometer_km": 1e15}, {"next_due_km": 1e15}):
        assert c.post(f"{API}/maintenance", json={**job, **bad}, headers=h["fm"]).status_code == 422, bad
    assert c.post(f"{API}/expenses", json={"category": "tolls", "amount": 1e14, "currency": "USD",
                                           "incurred_on": "2026-12-01"}, headers=h["fm"]).status_code == 422


def test_blank_names_are_refused(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"])
    now = datetime.now(timezone.utc)
    trip = {"vehicle_id": vid, "origin": "A", "destination": "B", "planned_departure": now.isoformat(),
            "planned_arrival": (now + timedelta(hours=1)).isoformat()}
    for path, body in (("/drivers", {"full_name": "   "}), ("/zones", {**ZONE, "name": "   "}),
                       ("/trips", {**trip, "origin": "  "}), ("/trips", {**trip, "destination": "  "}),
                       ("/maintenance", {"vehicle_id": vid, "kind": "service", "description": "  ",
                                         "performed_on": "2026-12-01"})):
        assert c.post(f"{API}{path}", json=body, headers=h["admin"]).status_code == 422, (path, body)
    did = _driver(c, h["fm"], "  Tendai Moyo ")
    assert c.get(f"{API}/drivers", headers=h["fm"]).json()[0]["full_name"] == "Tendai Moyo"
    assert c.patch(f"{API}/drivers/{did}", json={"full_name": "  "}, headers=h["fm"]).status_code == 422


# ---------- records that outlive their vehicle or driver ----------
def _trip(c, h, vid, start, **kw):
    r = c.post(f"{API}/trips", json={"vehicle_id": vid, "origin": "A", "destination": "B",
                                     "planned_departure": start.isoformat(),
                                     "planned_arrival": (start + timedelta(hours=2)).isoformat(), **kw}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_trip_can_be_corrected_after_its_driver_and_vehicle_were_removed(env):
    c, h, _ = env
    vid, did = _vehicle(c, h["admin"]), _driver(c, h["fm"])
    t = _trip(c, h["fm"], vid, datetime.now(timezone.utc) - timedelta(hours=5), driver_id=did)
    gone = _driver(c, h["fm"], "Someone else")
    for d in (did, gone):
        c.delete(f"{API}/drivers/{d}", headers=h["fm"])
    c.delete(f"{API}/vehicles/{vid}", headers=h["admin"])
    r = c.patch(f"{API}/trips/{t['id']}", json={"vehicle_id": vid, "driver_id": did, "notes": "fixed"}, headers=h["fm"])
    assert r.status_code == 200 and (r.json()["notes"], r.json()["driver_id"]) == ("fixed", did)
    # but a removed driver can't be newly put on a trip
    assert c.patch(f"{API}/trips/{t['id']}", json={"driver_id": gone}, headers=h["fm"]).status_code == 404


def test_trip_that_ran_early_can_be_marked_arrived(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"])
    t = _trip(c, h["fm"], vid, datetime.now(timezone.utc) + timedelta(hours=5))
    r = c.post(f"{API}/trips/{t['id']}/finish", json={}, headers=h["fm"])
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed" and r.json()["actual_departure"] == r.json()["actual_arrival"]


# ---------- zones and tracker texts ----------
def test_zone_count_leaves_out_removed_vehicles(env):
    c, h, _ = env
    zid = c.post(f"{API}/zones", json=ZONE, headers=h["admin"]).json()["id"]
    v1, v2 = _vehicle(c, h["admin"], "V1"), _vehicle(c, h["admin"], "V2")
    for v in (v1, v2):
        c.put(f"{API}/vehicles/{v}/zones", json={"zone_ids": [zid]}, headers=h["admin"])
    c.delete(f"{API}/vehicles/{v1}", headers=h["admin"])
    assert c.get(f"{API}/zones", headers=h["admin"]).json()[0]["vehicle_count"] == 1


def test_long_zone_name_still_reaches_the_tracker(env, monkeypatch):
    c, h, S = env
    sent = []

    async def send_command(self, device_id, data):
        sent.append(data)
        return "sent"
    monkeypatch.setattr(TraccarClient, "send_command", send_command)
    vid = _vehicle(c, h["admin"], "AFB 1234")
    with S() as db:
        db.get(Vehicle, uuid.UUID(vid)).traccar_device_id = 42
        db.commit()
    name = "Harare Central Distribution Warehouse and Yard, Southerton Industrial Area"
    zid = c.post(f"{API}/zones", json={**ZONE, "name": name}, headers=h["admin"]).json()["id"]
    c.put(f"{API}/vehicles/{vid}/zones", json={"zone_ids": [zid]}, headers=h["admin"])
    c.put(f"{API}/vehicles/{vid}/speed-alert", json={"speed_limit_kmh": 60, "sms_number": "0789727868"}, headers=h["admin"])
    r = c.post(f"{API}/vehicles/{vid}/tracker-sms", headers=h["admin"])
    assert r.status_code == 200 and r.json()["tracker_sms_status"] == "sent"
    assert all(len(x) <= 160 for x in sent) and any(name in x for x in sent)


# ---------- workshop status ----------
def test_planning_a_job_leaves_a_vehicle_set_to_in_workshop_alone(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"], "V1")
    c.patch(f"{API}/vehicles/{vid}", json={"status": "in_workshop"}, headers=h["fm"])
    job = {"vehicle_id": vid, "kind": "service", "description": "Next service", "performed_on": "2027-02-01"}
    jid = c.post(f"{API}/maintenance", json={**job, "status": "scheduled"}, headers=h["fm"]).json()["id"]
    assert _vehicles(c, h["fm"])["V1"]["status"] == "in_workshop"
    c.patch(f"{API}/maintenance/{jid}", json={"notes": "x"}, headers=h["fm"])
    c.delete(f"{API}/maintenance/{jid}", headers=h["fm"])
    assert _vehicles(c, h["fm"])["V1"]["status"] == "in_workshop"


# ---------- long lists ----------
def test_long_lists_can_be_read_in_pages(env):
    c, h, _ = env
    vid = _vehicle(c, h["admin"])
    for n in range(5):  # all on the same day, so only a tie-breaker keeps the pages apart
        c.post(f"{API}/fuel", json={"vehicle_id": vid, "occurred_at": "2026-12-01T08:00:00Z", "litres": 10 + n,
                                    "currency": "USD"}, headers=h["fm"])
        c.post(f"{API}/maintenance", json={"vehicle_id": vid, "kind": "service", "description": f"Job {n}",
                                           "performed_on": "2026-12-01"}, headers=h["fm"])
        c.post(f"{API}/expenses", json={"category": "tolls", "amount": 1 + n, "currency": "USD",
                                        "incurred_on": "2026-12-01"}, headers=h["fm"])
    for path in ("fuel", "maintenance", "expenses"):
        pages = [c.get(f"{API}/{path}?limit=2&offset={o}", headers=h["viewer"]).json() for o in (0, 2, 4)]
        assert [len(x) for x in pages] == [2, 2, 1], path
        assert len({r["id"] for x in pages for r in x}) == 5, path


# ---------- someone in two companies ----------
def test_sign_in_picks_the_company_joined_first(env):
    c, h, S = env
    with S() as db:  # "other" is in company B; they joined company A before that, though its row was written last
        uid = db.scalar(select(User.id).where(User.email == "other@x.io"))
        now = db.scalar(select(Membership).where(Membership.user_id == uid)).created_at
        org_a = db.scalar(select(Organization.id).where(Organization.slug == "a"))
        db.add(Membership(user_id=uid, organization_id=org_a, role=Role.viewer, created_at=now - timedelta(days=9)))
        db.commit()
    r = c.post(f"{API}/auth/login", json={"email": "other@x.io", "password": "pw-12345678"}).json()
    again = c.post(f"{API}/auth/refresh", json={"refresh_token": r["refresh_token"]}).json()
    got = [c.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {x['access_token']}"}).json()["organization"]
           for x in (r, again)]
    assert got == ["A", "A"]
