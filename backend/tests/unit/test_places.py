"""Which town or district is a position in? A small made-up map, then the real one."""
import pytest

from app.places.lookup import CELL_DEG, Place, PlaceMap, cell, load_places


def block(lat, lon, r):
    y, x = cell(lat, lon)
    return [(y + i, x + j) for i in range(-r, r + 1) for j in range(-r, r + 1)]


BIG, SMALL, HAMLET = Place("Bigtown", -18.0, 30.0, True), Place("Smallville", -18.0, 30.5, True), Place("Hut", -18.2, 30.2, False)
MAP = PlaceMap([(BIG, block(-18.0, 30.0, 10)), (SMALL, block(-18.0, 30.5, 1)), (HAMLET, block(-18.2, 30.2, 1))],
               [("Westland", [[(-19.0, 29.0), (-17.0, 29.0), (-17.0, 31.0), (-19.0, 31.0)]])])


def test_in_a_town():
    assert MAP.text(-18.0, 30.0) == "Bigtown" and MAP.town_at(-18.0, 30.0) == "Bigtown"


def test_a_small_village_is_named_but_is_not_a_town():
    assert MAP.text(-18.2, 30.2) == "Hut" and MAP.town_at(-18.2, 30.2) is None


def test_between_towns_gives_the_district_and_the_nearest_town():
    assert MAP.text(-18.0, 30.1) == "Westland district, 11 km from Bigtown"


def test_a_big_town_counts_as_nearer_than_a_small_one_the_same_way_off():
    assert MAP.text(-18.0, 30.255).endswith("from Bigtown")  # its edge is nearer, though its centre is not


def test_far_from_any_town_gives_the_district_alone():
    assert MAP.text(-18.9, 29.1) == "Westland district"


def test_outside_the_map():
    assert MAP.text(-26.2, 28.0) is None and MAP.town_at(-26.2, 28.0) is None


@pytest.mark.parametrize("name,lat,lon", [
    ("Harare", -17.8292, 31.0522), ("Bulawayo", -20.15, 28.5833), ("Norton", -17.8833, 30.7), ("Chivhu", -19.019, 30.897),
    ("Murehwa", -17.648, 31.787), ("Mazowe", -17.51, 30.97), ("Mutare", -18.9707, 32.6709), ("Beitbridge", -22.2167, 30.0)])
def test_real_towns(name, lat, lon):
    assert load_places().town_at(lat, lon) == name


def test_real_road_out_of_harare():
    m = load_places()
    assert m.text(-17.82328, 30.86204) == "Zvimba district, 19 km from Harare"
    assert m.text(-17.82328, 30.86204, leaving={"Harare"}) == "Zvimba district, 19 km from Norton"  # what lies ahead


def test_no_suburb_of_a_city_counts_as_a_town_of_its_own():
    names = {p.name for p in load_places()._places if p.main}
    assert not names & {"Cement", "Cathleen", "Lollies", "Emadramini", "Hillside", "Monef"}
