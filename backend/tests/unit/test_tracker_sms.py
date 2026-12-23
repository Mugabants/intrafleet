"""What the app tells an FMC920 so it texts from its own SIM (Teltonika parameter IDs from the FMB/FMC920 manual)."""
import pytest

from app.alerts.tracker_sms import TrackerZone, normalise_phone, tracker_commands

HARARE = TrackerZone(name="Harare", center_lat=-17.8292, center_lon=31.0522, radius_km=20)


def params(cmds):
    out = {}
    for c in cmds:
        assert c.startswith("setparam ") and len(c) <= 160
        for pair in c[len("setparam "):].split(";"):
            k, v = pair.split(":", 1)
            out[int(k)] = v
    return out


@pytest.mark.parametrize("raw,want", [("0789727868", "+263789727868"), ("078 972 7868", "+263789727868"),
                                      ("+263 78 972 7868", "+263789727868"), ("263789727868", "+263789727868"),
                                      ("+27821234567", "+27821234567")])
def test_normalise_phone(raw, want):
    assert normalise_phone(raw) == want


@pytest.mark.parametrize("bad", ["12345", "07899", "hello", "+2637899999999999"])
def test_normalise_phone_rejects(bad):
    with pytest.raises(ValueError):
        normalise_phone(bad)


def test_speed_and_zone_text_the_number():
    p = params(tracker_commands("AEH 2879", 60, HARARE, "+263789727868"))
    assert p[6000] == "+263789727868"                       # predefined number slot 1
    assert (p[11100], p[11104], p[7032]) == ("2", "60", "1")  # overspeeding on, 60 km/h, SMS to slot 1
    assert "AEH 2879" in p[8032] and "60" in p[8032]
    assert (p[20100], p[20101], p[20104], p[20105]) == ("2", "1", "0", "20000")  # zone 1: on, on exit, circle, metres
    assert (float(p[20106]), float(p[20107])) == (31.0522, -17.8292)              # X = longitude, Y = latitude
    assert p[7025] == "1" and "left Harare" in p[8025]


def test_off_when_nothing_set():
    p = params(tracker_commands("AEH 2879", None, None, None))
    assert (p[11100], p[7032], p[20100], p[7025]) == ("0", "0", "0", "0")


def test_no_number_turns_texts_off_but_keeps_nothing_else():
    p = params(tracker_commands("AEH 2879", 60, HARARE, None))
    assert (p[7032], p[7025]) == ("0", "0")


def test_text_cannot_break_the_command():
    p = params(tracker_commands("A;B:C", 60, TrackerZone("Zone;1:x", -17.8, 31.0, 5), "+263789727868"))
    assert ";" not in p[8032] + p[8025] and ":" not in p[8032] + p[8025]


def test_send_command_posts_to_traccar_commands_send():
    import asyncio

    import httpx

    from app.traccar.client import TraccarClient
    seen = []

    def handler(request):
        seen.append((request.url.path, request.content))
        return httpx.Response(202, json={})
    c = TraccarClient(base_url="http://traccar.test/api", token="t")
    c._http = httpx.AsyncClient(base_url=c.base_url, transport=httpx.MockTransport(handler))
    assert asyncio.run(c.send_command(1, "setparam 11104:60")) == "queued"
    assert seen[0][0] == "/api/commands/send" and b'"type":"custom"' in seen[0][1].replace(b" ", b"")
