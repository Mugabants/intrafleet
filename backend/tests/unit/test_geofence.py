"""The zone rule: 2 readings in a row on the other side of the edge change the state."""
from datetime import datetime, timedelta, timezone

from app.alerts.geofence import ZoneState, distance_km, evaluate_zone
from app.traccar.normalise import NormPosition

T0 = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)
HARARE = (-17.8292, 31.0522, 20.0)  # centre lat, lon, radius km
IN = (-17.83, 31.05)        # city centre
OUT = (-18.30, 31.05)       # ~52 km south


def pos(i, where):
    lat, lon = where
    return NormPosition(device_id=1, lat=lat, lon=lon, speed_kmh=50, course=0, fix_time=T0 + timedelta(seconds=10 * i),
                        server_time=None, ignition=True, battery_level=None, total_distance_km=None, valid=True, address=None)


def run(state, seq):
    return evaluate_zone(state, [pos(i, w) for i, w in enumerate(seq)], *HARARE)


def kinds(events):
    return [e.kind for e in events]


def test_distance_km():
    assert round(distance_km(-17.8292, 31.0522, -18.30, 31.05)) == 52


def test_settles_inside_quietly():
    state, events = run(ZoneState(inside=None, streak=0), [IN, IN])
    assert state.inside is True and events == []


def test_outside_at_start_alerts_once():
    state, events = run(ZoneState(inside=None, streak=0), [OUT, OUT, OUT])
    assert state.inside is False and kinds(events) == ["outside_at_start"]


def test_leaving_needs_two_readings():
    state, events = run(ZoneState(inside=True, streak=0), [IN, OUT, IN, IN])
    assert events == [] and state.inside is True
    state, events = run(ZoneState(inside=True, streak=0), [IN, OUT, OUT, OUT])
    assert kinds(events) == ["exit"] and events[0].position.lat == OUT[0] and state.inside is False


def test_coming_back():
    state, events = run(ZoneState(inside=False, streak=0), [OUT, IN, IN])
    assert kinds(events) == ["enter"] and state.inside is True


def test_streak_carries_across_calls():
    state, events = run(ZoneState(inside=True, streak=0), [OUT])
    assert events == [] and state.streak == 1
    state, events = evaluate_zone(state, [pos(5, OUT)], *HARARE)
    assert kinds(events) == ["exit"]


def test_edge_counts_as_inside():
    state, events = evaluate_zone(ZoneState(inside=None, streak=0), [pos(0, IN)], -17.83, 31.05, 0.0)
    assert state.streak == 1  # distance 0 <= radius 0: inside
