"""Distance, driving time, top speed and drives worked out from a tracker's positions. Pure functions."""
from datetime import datetime, timedelta, timezone

import pytest

from app.traccar.normalise import NormPosition
from app.usage.tracks import drives, segments, totals

T0 = datetime(2026, 12, 23, 8, 0, tzinfo=timezone.utc)
M_PER_DEG = 111_320.0


def pos(sec: float, north_m: float, kmh: float, ignition: bool | None = True, valid: bool = True) -> NormPosition:
    return NormPosition(device_id=7, lat=-17.8 + north_m / M_PER_DEG, lon=31.0, speed_kmh=kmh, course=0.0,
                        fix_time=T0 + timedelta(seconds=sec), server_time=None, ignition=ignition, battery_level=None,
                        total_distance_km=None, valid=valid, address=None)


def cruise(start_s: int, start_m: float, seconds: int, kmh: float, step: int = 10) -> list[NormPosition]:
    return [pos(start_s + s, start_m + kmh / 3.6 * s, kmh) for s in range(0, seconds + 1, step)]


def test_steady_drive_gives_distance_time_and_speeds():
    t = totals(segments(cruise(0, 0, 600, 60)))
    assert t.distance_km == pytest.approx(10.0, abs=0.05)
    assert t.moving_seconds == pytest.approx(600)
    assert t.average_speed_kmh == pytest.approx(60, abs=0.5)
    assert t.top_speed_kmh == 60 and t.top_speed_at == T0


def test_order_of_positions_does_not_matter():
    track = cruise(0, 0, 600, 60)
    assert totals(segments(track[::-1])) == totals(segments(track))


def test_top_speed_is_the_highest_reading_and_when():
    track = cruise(0, 0, 100, 60) + [pos(110, 1850, 88), pos(120, 2050, 70)]
    t = totals(segments(track))
    assert t.top_speed_kmh == 88 and t.top_speed_at == T0 + timedelta(seconds=110)


def test_parked_gps_jitter_is_not_distance():
    # a parked tracker with the engine running wanders about 20 m and claims 6-10 km/h
    t = totals(segments([pos(s * 5, (s % 4) * 6, 6 + s % 4) for s in range(200)]))
    assert t.distance_km == 0 and t.moving_seconds == 0
    assert t.top_speed_kmh is None and t.average_speed_kmh is None


def test_slow_traffic_that_really_moves_counts():
    t = totals(segments(cruise(0, 0, 600, 8)))
    assert t.distance_km == pytest.approx(1.33, abs=0.1)


def test_waiting_time_does_not_drag_the_average_down():
    wait = [pos(600 + s, 10_000, 0) for s in range(10, 200, 10)]
    t = totals(segments(cruise(0, 0, 600, 60) + wait + cruise(800, 10_000, 600, 60)))
    assert t.distance_km == pytest.approx(20, abs=0.1)
    assert t.average_speed_kmh == pytest.approx(60, abs=2)


def test_lost_signal_counts_the_distance_but_not_as_speed():
    # 10 minutes without a report, 8 km further on: the distance is real, the driving time is unknown
    t = totals(segments(cruise(0, 0, 600, 60) + cruise(1200, 18_000, 600, 60)))
    assert t.distance_km == pytest.approx(28, abs=0.1)
    assert t.moving_seconds == pytest.approx(1200)
    assert t.average_speed_kmh == pytest.approx(60, abs=0.5)


def test_parked_overnight_adds_nothing():
    t = totals(segments([pos(h * 3600, h % 2 * 15, 0, ignition=False) for h in range(10)]))
    assert t.distance_km == 0 and t.moving_seconds == 0


def test_invalid_fixes_and_impossible_jumps_are_ignored():
    track = cruise(0, 0, 600, 60)
    bad = [pos(305, 900_000, 60), pos(306, 5_000, 180, valid=False)]
    t = totals(segments(track + bad))
    assert t.distance_km == pytest.approx(10.0, abs=0.05) and t.top_speed_kmh == 60


def test_one_bad_first_fix_does_not_hide_the_rest():
    t = totals(segments([pos(-10, 900_000, 0)] + cruise(0, 0, 600, 60)))
    assert t.distance_km == pytest.approx(10.0, abs=0.05)


def test_drives_split_at_a_long_stop():
    wait = [pos(600 + s, 10_000, 0, ignition=False) for s in range(60, 1200, 60)]
    first, second = drives(cruise(0, 0, 600, 60) + wait + cruise(1800, 10_000, 300, 40))
    assert first.start == T0 and first.end == T0 + timedelta(seconds=600)
    assert first.totals.distance_km == pytest.approx(10, abs=0.05)
    assert second.start == T0 + timedelta(seconds=1800) and second.totals.top_speed_kmh == 40


@pytest.mark.parametrize("minutes, count", [(6, 1), (9, 1), (10, 2), (11, 2)])
def test_a_stop_ends_a_drive_from_ten_minutes(minutes, count):
    leaves = 600 + minutes * 60
    wait = [pos(s, 10_000, 0, ignition=False) for s in range(660, leaves, 60)]
    found = drives(cruise(0, 0, 600, 60) + wait + cruise(leaves, 10_000, 300, 40))
    assert len(found) == count
    assert sum(d.totals.distance_km for d in found) == pytest.approx(13.33, abs=0.05)  # nothing lost either way


def test_traffic_light_does_not_split_a_drive():
    wait = [pos(600 + s, 10_000, 0) for s in range(10, 120, 10)]
    (one,) = drives(cruise(0, 0, 600, 60) + wait + cruise(720, 10_000, 300, 40))
    # while waiting the vehicle stands still where it stopped, at 0 km/h
    waiting = [p for p in one.points if T0 + timedelta(seconds=620) <= p.at <= T0 + timedelta(seconds=700)]
    assert waiting and all(p.speed_kmh == 0 for p in waiting) and len({(p.lat, p.lon) for p in waiting}) == 1


def test_tiny_movements_are_not_drives():
    assert drives(cruise(0, 0, 20, 15)) == []
    assert drives([]) == [] and drives([pos(0, 0, 50)]) == []
