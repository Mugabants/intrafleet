"""Client zones and which zones each vehicle must stay inside. SQLite in memory; Traccar is not contacted."""
import os

os.environ["ALERTS_ENABLED"] = "false"

from tests.integration.test_records import API, _vehicle, env  # noqa: F401  (shared fixture)

HARARE = {"name": "Harare", "center_lat": -17.8292, "center_lon": 31.0522, "radius_km": 20}


def _zone(c, h, **kw):
    r = c.post(f"{API}/zones", json={**HARARE, **kw}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_admin_creates_zone_everyone_sees_it(env):
    c, h, _ = env
    zid = _zone(c, h["admin"])
    listed = c.get(f"{API}/zones", headers=h["viewer"]).json()
    assert [(z["id"], z["name"], z["radius_km"], z["vehicle_count"]) for z in listed] == [(zid, "Harare", 20, 0)]
    assert c.post(f"{API}/zones", json=HARARE, headers=h["fm"]).status_code == 403


def test_zone_validation(env):
    c, h, _ = env
    for bad in ({"center_lat": 95}, {"center_lon": 200}, {"radius_km": 0}, {"radius_km": 600}, {"name": ""}):
        assert c.post(f"{API}/zones", json={**HARARE, **bad}, headers=h["admin"]).status_code == 422, bad


def test_edit_and_delete_zone(env):
    c, h, _ = env
    zid = _zone(c, h["admin"])
    r = c.patch(f"{API}/zones/{zid}", json={"radius_km": 25}, headers=h["admin"])
    assert r.status_code == 200 and r.json()["radius_km"] == 25
    assert c.delete(f"{API}/zones/{zid}", headers=h["admin"]).status_code == 204
    assert c.get(f"{API}/zones", headers=h["admin"]).json() == []


def test_assign_zones_to_vehicle(env):
    c, h, _ = env
    zid, vid = _zone(c, h["admin"]), _vehicle(c, h["admin"])
    r = c.put(f"{API}/vehicles/{vid}/zones", json={"zone_ids": [zid]}, headers=h["admin"])
    assert r.status_code == 200 and r.json()["zone_ids"] == [zid]
    assert c.get(f"{API}/vehicles", headers=h["viewer"]).json()[0]["zone_ids"] == [zid]
    assert c.get(f"{API}/zones", headers=h["viewer"]).json()[0]["vehicle_count"] == 1
    assert c.put(f"{API}/vehicles/{vid}/zones", json={"zone_ids": [zid]}, headers=h["fm"]).status_code == 403
    c.delete(f"{API}/zones/{zid}", headers=h["admin"])  # a deleted zone stops applying
    assert c.get(f"{API}/vehicles", headers=h["viewer"]).json()[0]["zone_ids"] == []


def test_zones_stay_inside_their_client(env):
    c, h, _ = env
    zid, vid = _zone(c, h["admin"]), _vehicle(c, h["admin"])
    other_zone = _zone(c, h["other"], name="Bulawayo")
    assert c.get(f"{API}/zones", headers=h["other"]).json()[0]["name"] == "Bulawayo"
    assert c.patch(f"{API}/zones/{zid}", json={"radius_km": 5}, headers=h["other"]).status_code == 404
    assert c.delete(f"{API}/zones/{zid}", headers=h["other"]).status_code == 404
    # another client's zone can't be put on this client's vehicle
    assert c.put(f"{API}/vehicles/{vid}/zones", json={"zone_ids": [other_zone]}, headers=h["admin"]).status_code == 404


def test_zone_alert_lists_its_zone_name(env):
    import uuid
    from datetime import datetime, timezone

    from app.models import Alert, Vehicle
    c, h, S = env
    zid, vid = _zone(c, h["admin"]), _vehicle(c, h["admin"])
    with S() as db:
        v = db.get(Vehicle, uuid.UUID(vid))
        db.add(Alert(organization_id=v.organization_id, vehicle_id=v.id, zone_id=uuid.UUID(zid), kind="zone_exit",
                     severity="warning", status="open", description="AAA 111 left Harare", dedupe_key="z1",
                     started_at=datetime.now(timezone.utc), lat=-18.3, lon=31.05))
        db.commit()
    a = c.get(f"{API}/alerts", headers=h["viewer"]).json()[0]
    assert (a["kind"], a["zone_name"]) == ("zone_exit", "Harare")


def test_changing_a_vehicles_zones_starts_its_towns_afresh(env):
    import uuid

    from app.models import TownWatch
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    a, b = (c.post(f"{API}/zones", headers=h["admin"], json={"name": n, "center_lat": -17.8, "center_lon": 31.0, "radius_km": 5}).json()["id"]
            for n in ("A", "B"))

    def left_over():
        with S() as db:
            db.merge(TownWatch(vehicle_id=uuid.UUID(vid), current="Norton", streak=0, seen={}))
            db.commit()

    def forgotten():
        with S() as db:
            return db.get(TownWatch, uuid.UUID(vid)) is None

    put = lambda ids: c.put(f"{API}/vehicles/{vid}/zones", headers=h["admin"], json={"zone_ids": ids})  # noqa: E731
    left_over()
    assert put([a]).status_code == 200 and forgotten()
    left_over()
    assert put([a]).status_code == 200 and not forgotten()  # saved without a change
    assert c.patch(f"{API}/zones/{a}", headers=h["admin"], json={"radius_km": 9}).status_code == 200 and forgotten()
    left_over()
    assert c.delete(f"{API}/zones/{a}", headers=h["admin"]).status_code == 204 and forgotten()


def test_alert_lists_the_place(env):
    import uuid

    from app.models import Alert, Vehicle
    c, h, S = env
    vid = _vehicle(c, h["admin"])
    with S() as db:
        org = db.get(Vehicle, uuid.UUID(vid)).organization_id
        db.add(Alert(organization_id=org, vehicle_id=uuid.UUID(vid), kind="town_enter", severity="info", dedupe_key="t",
                     description="entered Norton", place="Norton"))
        db.commit()
    assert c.get(f"{API}/alerts", headers=h["admin"]).json()[0]["place"] == "Norton"
