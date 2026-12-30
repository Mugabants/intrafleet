"""When an engine may be cut off, and what the tracker's answer means. Pure rules: no database or network."""
from datetime import datetime, timedelta, timezone

import pytest

from app.engine import rules
from app.traccar.normalise import NormPosition

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
M = 1 / 111_320


def at(ago_s: float, kmh: float | None = 0.0, metres: float = 0.0, valid: bool = True, ignition=False) -> NormPosition:
    t = NOW - timedelta(seconds=ago_s)
    return NormPosition(device_id=7, lat=-17.8 + metres * M, lon=31.0, speed_kmh=kmh, course=None, fix_time=t,
                        server_time=t, ignition=ignition, battery_level=None, total_distance_km=None, valid=valid,
                        address=None)


def test_a_parked_vehicle_may_be_cut_off():
    assert rules.why_not(at(5), [at(s) for s in (5, 60, 115)], NOW) is None
    assert rules.why_not(at(50 * 60), [], NOW) is None  # parked trackers report about once an hour


@pytest.mark.parametrize("ignition", [True, False, None])
def test_never_while_driving_whatever_the_ignition_says(ignition):
    """The ignition wire has been seen reading Off at driving speed."""
    assert "moving" in rules.why_not(at(3, 60, ignition=ignition), [], NOW)
    assert "moving" in rules.why_not(at(3, 14, ignition=ignition), [], NOW)


def test_not_while_creeping_in_traffic():
    history = [at(s, 8, metres=-s * 2) for s in (3, 20, 40, 60)]
    assert "moving" in rules.why_not(at(3, 8), history, NOW)


def test_gps_jitter_on_a_parked_vehicle_is_not_movement():
    assert rules.why_not(at(3, 8), [at(s, 7, metres=s % 9) for s in (3, 20, 40, 60)], NOW) is None


def test_not_at_a_red_light():
    """Standing still now, but driving less than two minutes ago."""
    assert "2 minutes" in rules.why_not(at(3), [at(3), at(30), at(90, 45, metres=-300)], NOW)
    assert rules.why_not(at(3), [at(3), at(119)], NOW) is None


def test_not_after_rolling_along_slowly():
    assert "2 minutes" in rules.why_not(at(3), [at(3), at(100, 9, metres=-80)], NOW)


def test_not_without_knowing_where_it_is_now():
    assert rules.why_not(None, [], NOW)
    assert "GPS" in rules.why_not(at(3, valid=False), [], NOW)  # without a fix the tracker repeats the last place at 0 km/h
    assert "GPS" in rules.why_not(at(3, None), [], NOW)
    assert "too long ago" in rules.why_not(at(71 * 60), [], NOW)


def test_the_history_asked_for_covers_the_rules():
    assert rules.history_start(at(3), NOW) == NOW - timedelta(minutes=2)
    assert rules.history_start(at(1800, 8), NOW) == NOW - timedelta(seconds=1860)  # what it did just before that report


def test_the_commands():
    """Off carries a speed limit the tracker checks itself; on is unconditional."""
    assert rules.COMMAND == {"cut": "setdigout 1 0 10", "restore": "setdigout 0"}


@pytest.mark.parametrize("action,text,want", [
    ("cut", "DOUT1:1 Timeout:INFINITY", "confirmed"), ("cut", "DOUT1:ON Timeout:INFINITY", "confirmed"),
    ("cut", "DOUT1:Already set to 1", "confirmed"), ("restore", "DOUT1:0 Timeout:INFINITY", "confirmed"),
    ("restore", "DOUT1:Already set to 0", "confirmed"), ("cut", "DOUT1:Command not executed-NOFIX", "refused"),
    ("cut", "DOUT1:Is disabled from CFG", "refused"), ("cut", "DOUT1:SCENARIO", "refused"),
    ("cut", "DOUT1:IGNORED", "refused"), ("cut", "ERR:Bad Syntax", "refused"),
])
def test_reading_the_answer(action, text, want):
    status, problem = rules.read_reply(action, text)
    assert status == want and (problem is None) == (want == "confirmed")


@pytest.mark.parametrize("action,text", [("cut", "DOUT1:0 Timeout:INFINITY"), ("restore", "DOUT1:1 Timeout:INFINITY"),
                                         ("cut", "New value 6000:1"), ("cut", ""), ("cut", "DOUT1:10")])
def test_answers_to_something_else_are_left_alone(action, text):
    assert rules.read_reply(action, text) is None
