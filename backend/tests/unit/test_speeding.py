"""The speeding episode rule: 2 readings over the limit in a row start an episode, one at or below ends it."""
from datetime import datetime, timedelta, timezone

from app.alerts.speeding import COOLDOWN, WatchState, evaluate
from app.traccar.normalise import NormPosition

T0 = datetime(2026, 12, 23, 10, 0, tzinfo=timezone.utc)
LIMIT = 80.0


def pos(i: int, kmh: float | None, step_s: int = 10) -> NormPosition:
    return NormPosition(device_id=1, lat=-17.8 + i * 1e-4, lon=31.0, speed_kmh=kmh, course=0, fix_time=T0 + timedelta(seconds=i * step_s),
                        server_time=None, ignition=True, battery_level=None, total_distance_km=None, valid=True, address=None)


def fresh() -> WatchState:
    return WatchState(over_streak=0, open=False, last_ended_at=None)


def kinds(events):
    return [e.kind for e in events]


def test_single_spike_is_ignored():
    state, events = evaluate(fresh(), [pos(0, 70), pos(1, 95), pos(2, 70)], LIMIT)
    assert events == [] and state.over_streak == 0 and not state.open


def test_two_overs_start_episode():
    state, events = evaluate(fresh(), [pos(0, 70), pos(1, 85), pos(2, 90)], LIMIT)
    assert kinds(events) == ["start"] and events[0].top_speed_kmh == 90 and events[0].position.fix_time == pos(2, 90).fix_time
    assert state.open


def test_long_episode_one_start_updates_top_speed():
    state, events = evaluate(fresh(), [pos(0, 85), pos(1, 90), pos(2, 88), pos(3, 104), pos(4, 99)], LIMIT)
    assert kinds(events) == ["start", "update"] and events[1].top_speed_kmh == 104


def test_episode_ends_at_or_below_limit():
    state, events = evaluate(fresh(), [pos(0, 85), pos(1, 90), pos(2, 80)], LIMIT)
    assert kinds(events) == ["start", "end"] and not state.open and state.last_ended_at == pos(2, 80).fix_time


def test_cooldown_suppresses_new_episode():
    seq = [pos(0, 85), pos(1, 90), pos(2, 60), pos(3, 85), pos(4, 90)]  # second burst 10 s after the first ended
    state, events = evaluate(fresh(), seq, LIMIT)
    assert kinds(events) == ["start", "end"] and not state.open


def test_after_cooldown_new_episode():
    late = int(COOLDOWN.total_seconds() // 10) + 5
    seq = [pos(0, 85), pos(1, 90), pos(2, 60), pos(late, 85), pos(late + 1, 90)]
    _, events = evaluate(fresh(), seq, LIMIT)
    assert kinds(events) == ["start", "end", "start"]


def test_streak_carries_across_calls():
    state, events = evaluate(fresh(), [pos(0, 85)], LIMIT)
    assert events == [] and state.over_streak == 1
    state, events = evaluate(state, [pos(1, 86)], LIMIT)
    assert kinds(events) == ["start"]


def test_readings_without_speed_are_skipped():
    _, events = evaluate(fresh(), [pos(0, 85), pos(1, None), pos(2, 90)], LIMIT)
    assert kinds(events) == ["start"]
