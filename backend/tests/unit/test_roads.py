"""Which road a position is on, and the last road of a drive. A little made-up map, then the real one."""
from datetime import datetime, timedelta, timezone

import pytest

from app.roads.last_road import LastRoad, follow, road_text
from app.roads.lookup import DATA, RoadMap, load_roads
from app.traccar.normalise import NormPosition

LAT, LON = -17.80, 31.00
M = 1 / 111_320  # a metre north, in degrees
E = M / 0.9521  # a metre east at this latitude
T0 = datetime(2026, 12, 24, 8, tzinfo=timezone.utc)


def at(north: float, east: float) -> tuple[float, float]:
    return LAT + north * M, LON + east * E


# Main Road runs east; First Street crosses it at 500 m, Side Street leaves it at 1000 m, and an unnamed road at 1500 m
MAP = RoadMap.build([("Main Road", [at(0, -200), at(0, 3000)]), ("First Street", [at(-400, 500), at(400, 500)]),
                     ("Side Street", [at(0, 1000), at(600, 1000)]), ("", [at(0, 1500), at(600, 1500)])])


def trip(*corners: tuple[float, float], kmh: float = 36, step_s: int = 5, start: datetime = T0) -> list[NormPosition]:
    """Drive through the corners (metres north, metres east) at a steady speed, then stand still, engine off."""
    import math
    out, t = [], start
    for (n1, e1), (n2, e2) in zip(corners, corners[1:]):
        length = math.hypot(n2 - n1, e2 - e1)
        course = math.degrees(math.atan2(e2 - e1, n2 - n1)) % 360
        steps = max(1, round(length / (kmh / 3.6 * step_s)))
        for i in range(steps):
            f = i / steps
            out.append(pos(n1 + (n2 - n1) * f, e1 + (e2 - e1) * f, t, kmh, course))
            t += timedelta(seconds=step_s)
    out.append(pos(*corners[-1], t, 0, out[-1].course, ignition=False))
    return out


def pos(n, e, t, kmh=0.0, course=0.0, ignition=True) -> NormPosition:
    lat, lon = at(n, e)
    return NormPosition(1, lat, lon, kmh, course, t, t, ignition, None, None, True, None)


def last(history, before=None):
    return follow(before, history, MAP)


def text(history, before=None):
    end = history[-1]
    return road_text(last(history, before), end.lat, end.lon, MAP)


# ---------- one position ----------
def test_nearest_road_within_reach():
    assert MAP.match(*at(8, 700)).name == "Main Road"
    assert MAP.match(*at(100, 700)) is None


def test_heading_decides_at_a_junction():
    assert MAP.match(*at(4, 497), course=90).name == "Main Road"
    assert MAP.match(*at(4, 497), course=0).name == "First Street"
    assert MAP.match(*at(4, 497), course=180).name == "First Street"  # either way along it


def test_unnamed_road_is_not_called_after_its_neighbour():
    m = MAP.match(*at(25, 1500), course=0)
    assert m is not None and m.name is None


# ---------- a whole drive ----------
def test_parked_on_the_road_it_drove_along():
    assert text(trip((0, 0), (0, 800))) == "Main Road"


def test_crossing_a_street_does_not_count_as_driving_on_it():
    assert text(trip((0, 300), (0, 530))) == "Main Road"


def test_turning_into_a_street_and_parking_there():
    assert text(trip((0, 0), (0, 1000), (300, 1000))) == "Side Street"


def test_short_way_into_a_street_still_counts():
    assert text(trip((0, 0), (0, 1000), (60, 1000))) == "Side Street"


def test_pulling_into_a_yard_keeps_the_road_outside():
    """Parked 90 m off the road, where the map has nothing: the case this is for."""
    assert text(trip((0, 0), (0, 700), (90, 700))) == "Main Road"


def test_unnamed_side_road_says_so_and_names_the_road_it_left():
    assert text(trip((0, 0), (0, 1500), (300, 1500))) == "Unnamed road, off Main Road"


def test_far_from_the_last_named_road():
    assert text(trip((0, 0), (0, 1500), (4000, 1500), kmh=72)) == "Unnamed road, last on Main Road"


def test_drifting_while_parked_changes_nothing():
    d = trip((0, 0), (0, 960))
    drift = [pos(5 * (i % 3), 990 + 8 * (i % 2), d[-1].fix_time + timedelta(minutes=i + 1), 4.0, 0.0) for i in range(40)]
    assert text(d + drift) == "Main Road"


def test_carries_on_from_what_was_saved():
    d = trip((0, 0), (0, 1500), (300, 1500))
    half = last(d[:12])
    assert half.name == "Main Road"
    assert last(d, half) == last(d)


def test_hourly_reports_after_parking_change_nothing():
    d = trip((0, 0), (0, 1000), (300, 1000))
    saved = last(d)
    later = [pos(300, 1000, d[-1].fix_time + timedelta(hours=h), ignition=False) for h in (1, 2, 3)]
    assert last(d + later, saved) == saved
    assert last(later, saved) == saved


def test_nothing_known():
    assert last([]) is None
    assert road_text(None, *at(0, 0), MAP) is None  # not even that the road has no name


def test_leaving_the_map_forgets_the_road():
    assert road_text(LastRoad("Main Road", T0, LAT, LON, True), -26.2, 28.0, MAP) is None  # Johannesburg


# ---------- the real map ----------
@pytest.mark.parametrize("lat,lon,course,name", [
    (-17.8292, 31.0522, None, None),  # somewhere in the centre: only that it answers
])
def test_real_map_loads(lat, lon, course, name):
    roads = load_roads()
    assert DATA.exists() and roads.covers(lat, lon) and not roads.covers(-26.2, 28.0)
    assert len(roads.names) > 1000 and "Samora Machel Avenue" in roads.names
