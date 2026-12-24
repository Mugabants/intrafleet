"""When does a vehicle count as having entered a town? Readings in, "entered" events out."""
from datetime import datetime, timedelta, timezone

import pytest

from app.alerts.towns import HOME, NOWHERE, TownState, evaluate_towns
from app.traccar.normalise import NormPosition

T0 = datetime(2026, 12, 24, 14, 0, tzinfo=timezone.utc)
START = TownState(current=HOME)


def run(state, *readings):
    """Each reading is (minute, where)."""
    where = {T0 + timedelta(minutes=m): w for m, w in readings}
    ps = [NormPosition(1, 0.0, 0.0, 60.0, 0.0, t, t, True, None, None, True, None) for t in where]
    state, events = evaluate_towns(state, ps, lambda p: where[p.fix_time])
    return state, [(name, int((p.fix_time - T0).total_seconds() / 60)) for name, p in events]


def test_each_town_on_the_way_is_told_once():
    _, events = run(START, (0, HOME), (1, NOWHERE), (2, NOWHERE), (3, "Norton"), (4, "Norton"), (5, "Norton"),
                    (6, NOWHERE), (7, NOWHERE), (8, "Chegutu"), (9, "Chegutu"))
    assert events == [("Norton", 4), ("Chegutu", 9)]


def test_one_stray_reading_is_ignored():
    assert run(START, (0, NOWHERE), (1, NOWHERE), (2, "Norton"), (3, NOWHERE), (4, "Norton"), (5, NOWHERE))[1] == []


def test_in_and_out_at_the_edge_is_told_once():
    s, events = run(START, (0, "Norton"), (1, "Norton"), (2, NOWHERE), (3, NOWHERE), (4, "Norton"), (5, "Norton"))
    assert events == [("Norton", 1)]
    assert run(s, (20, NOWHERE), (21, NOWHERE), (50, "Norton"), (51, "Norton"))[1] == []


def test_told_again_when_it_returns_much_later():
    s, _ = run(START, (0, "Norton"), (1, "Norton"), (2, NOWHERE), (3, NOWHERE))
    assert run(s, (100, "Norton"), (101, "Norton"))[1] == [("Norton", 101)]


def test_parked_in_town_all_night_is_not_told_again():
    s, _ = run(START, (0, "Norton"), (1, "Norton"))
    assert run(s, (600, "Norton"), (900, "Norton"))[1] == []


def test_a_new_trip_from_home_is_told_again():
    s, _ = run(START, (0, "Norton"), (1, "Norton"), (10, HOME), (11, HOME))
    assert run(s, (20, "Norton"), (21, "Norton"))[1] == [("Norton", 21)]


def test_already_in_a_town_when_first_seen_is_quiet():
    s, events = run(TownState(), (0, "Norton"), (1, "Norton"), (2, "Norton"))
    assert events == [] and s.current == "Norton"
    assert run(s, (5, "Chegutu"), (6, "Chegutu"))[1] == [("Chegutu", 6)]


def test_it_carries_on_from_one_pass_to_the_next():
    s, events = run(START, (0, NOWHERE), (1, "Norton"))
    assert events == []
    assert run(s, (2, "Norton"))[1] == [("Norton", 2)]
