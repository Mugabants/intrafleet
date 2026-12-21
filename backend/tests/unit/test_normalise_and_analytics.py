"""MOCKED-fixture unit tests (shapes follow Traccar's openapi.yaml; NOT a live Traccar integration test)."""
import math
from datetime import timedelta

from app.analytics import engine as a
from app.core.units import knots_to_kmh, meters_to_km
from app.traccar.normalise import classify_status, normalise_position, normalise_trip, parse_ts, trail_points, travelled_m

POS = {"deviceId": 7, "latitude": -17.8292, "longitude": 31.0522, "speed": 10.0, "course": 90,
       "fixTime": "2026-11-13T08:00:00.000+00:00", "serverTime": "2026-11-13T08:00:01Z", "valid": True,
       "attributes": {"ignition": True, "batteryLevel": 82, "totalDistance": 123456.0}}


def test_units():
    assert math.isclose(knots_to_kmh(10), 18.52)
    assert meters_to_km(2500) == 2.5
    assert knots_to_kmh(None) is None


def test_position_normalised():
    p = normalise_position(POS)
    assert p and math.isclose(p.speed_kmh, 18.52) and p.ignition is True
    assert p.total_distance_km == 123.456 and p.fix_time.tzinfo is not None


def test_invalid_coordinates_rejected():
    assert normalise_position({**POS, "latitude": 95}) is None
    assert normalise_position({**POS, "longitude": None}) is None
    assert normalise_position({k: v for k, v in POS.items() if k != "deviceId"}) is None


def test_ignition_absent_is_none_not_false():
    p = normalise_position({**POS, "attributes": {}})
    assert p.ignition is None


def test_status_classification():
    moving = normalise_position(POS)
    assert classify_status("online", moving) == "moving"
    stopped_ign = normalise_position({**POS, "speed": 0})
    assert classify_status("online", stopped_ign) == "idling"
    stopped_noign = normalise_position({**POS, "speed": 0, "attributes": {}})
    assert classify_status("online", stopped_noign) == "parked"  # never idling without ignition data
    assert classify_status("offline", moving) == "offline"
    assert classify_status("unknown", moving) == "unknown"
    assert classify_status("online", moving, disabled=True) == "inactive"
    assert classify_status("online", None) == "unknown"


def _at(kmh, **attrs):
    return normalise_position({**POS, "speed": kmh / 1.852, "attributes": attrs})


def test_gps_jitter_on_a_stationary_vehicle_is_not_movement():
    # Readings from a parked FMC920: 6-10 km/h while staying within about 20 m.
    for kmh in (6, 8, 9, 10):
        assert classify_status("online", _at(kmh, ignition=False)) == "parked"
        assert classify_status("online", _at(kmh, ignition=True)) == "idling"
        assert classify_status("online", _at(kmh)) == "parked"


def test_real_movement_is_still_moving():
    assert classify_status("online", _at(15, ignition=True)) == "moving"
    assert classify_status("online", _at(15)) == "moving"
    assert classify_status("online", _at(15, ignition=False)) == "parked"
    assert classify_status("online", _at(40, ignition=False)) == "moving"  # towed, or ignition wire not connected


def test_slow_driving_is_moving_when_distance_is_covered():
    slow = _at(8, ignition=True)
    assert classify_status("online", slow, travelled=80) == "moving"
    assert classify_status("online", slow, travelled=15) == "idling"  # jitter
    assert classify_status("online", _at(0, ignition=True), travelled=80) == "idling"  # just stopped
    assert classify_status("online", _at(8, ignition=False), travelled=80) == "parked"


def test_travelled_counts_only_the_last_minute():
    def at(second, lat):
        return normalise_position({**POS, "latitude": lat, "fixTime": f"2026-12-21T18:{second // 60:02}:{second % 60:02}Z"})
    latest = at(120, -17.8280)
    assert travelled_m(latest, [at(80, -17.8290), latest]) > 100
    assert travelled_m(latest, [at(30, -17.8290), latest]) == 0  # too old to count
    assert travelled_m(latest, []) == 0


def test_trail_keeps_corners_and_drops_parked_jitter():
    def at(second, lat, lon, ign=True):
        return normalise_position({**POS, "latitude": lat, "longitude": lon, "speed": 5, "valid": True,
                                   "attributes": {"ignition": ign}, "fixTime": f"2026-12-21T18:00:{second:02}Z"})
    a, corner, b = at(1, -17.829, 31.05), at(5, -17.828, 31.05), at(9, -17.828, 31.051)
    jitter = [at(20, -17.8281, 31.0511, ign=False), at(30, -17.8279, 31.0509, ign=False)]
    assert trail_points([b, a, corner, *jitter]) == [[31.05, -17.829], [31.05, -17.828], [31.051, -17.828]]


def test_parked_vehicle_stays_parked_between_hourly_reports():
    off, on = _at(0, ignition=False), _at(0, ignition=True)
    for traccar_status in ("unknown", "offline"):
        assert classify_status(traccar_status, off, silent_for=timedelta(minutes=65)) == "parked"
        assert classify_status(traccar_status, off, silent_for=timedelta(minutes=75)) == "offline"
        assert classify_status(traccar_status, on, silent_for=timedelta(minutes=15)) == traccar_status  # lost while running
        assert classify_status(traccar_status, off) == traccar_status


def test_trip_conversion():
    t = normalise_trip({"deviceId": 7, "distance": 15000, "duration": 1800, "averageSpeed": 20, "maxSpeed": 40,
                        "startTime": "2026-11-13T06:00:00Z", "endTime": "2026-11-13T06:30:00Z"})
    assert t["distance_km"] == 15 and math.isclose(t["max_speed_kmh"], 74.08)
    assert t["start_time"] == parse_ts("2026-11-13T06:00:00Z")


def test_average_speed_and_utilisation():
    assert a.average_speed_kmh(60, 3600) == 60
    assert a.average_speed_kmh(60, 0) is None and a.average_speed_kmh(None, 10) is None
    assert a.utilisation_pct(3600, 7200) == 50
    assert a.utilisation_pct(1, 0) is None


def test_fuel_efficiency_requires_min_distance():
    assert a.fuel_efficiency_l_per_100km(10, 100) == 10
    assert a.fuel_efficiency_l_per_100km(1, 5) is None  # too short to be meaningful
    assert a.fuel_cost_per_km(50, 100) == 0.5 and a.fuel_cost_per_km(50, None) is None


def test_fuel_provenance_priority():
    assert a.best_fuel_figure(5, 6, 7).source == "measured"
    assert a.best_fuel_figure(None, 6, 7).source == "purchased"
    f = a.best_fuel_figure(None, None, 7)
    assert f.source == "estimated" and f.confidence == "low"
    assert a.best_fuel_figure(None, None, None).litres is None


def test_fuel_anomaly_not_assessed_on_estimates():
    assert a.fuel_anomaly(10, 20, source="estimated") is None
    assert a.fuel_anomaly(10, 20, source="measured") is True
    assert a.fuel_anomaly(10, 11, source="purchased") is False


def test_driver_score_excludes_unsupported_events():
    s = a.driver_score(200, {"speeding": 2, "harsh_braking": None, "harsh_acceleration": None, "excessive_idling": 0})
    assert s.score is not None and "harsh_braking" in s.unavailable_events
    assert math.isclose(s.score, 100 - 4.0 * 2 / 200 * 100)
    assert a.driver_score(200, {k: None for k in a.DriverScoreConfig().weights}).score is None
    assert a.driver_score(3, {"speeding": 1}).score is None


def test_route_adherence_only_when_planned():
    assert a.route_adherence_pct(10, 9, False) is None
    assert a.route_adherence_pct(10, 9, True) == 90
