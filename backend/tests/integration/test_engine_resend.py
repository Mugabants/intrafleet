"""Sending an engine command again until the tracker answers. Traccar is faked."""
import asyncio
import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

import app.api.engine as engine_api
import app.engine.runner as runner
from app.models import EngineCommand, Vehicle
from app.traccar.client import TraccarError
from tests.integration.test_engine_cutoff import (DEV, cut, env, fitted, later, live, now, restore,  # noqa: F401
                                                  tracker)

CUT, ON = "setdigout 1 0 10", "setdigout 0"


@pytest.fixture(autouse=True)
def fresh():
    runner.last_try.clear()


def go(S, t, after_s=0):
    """One pass of the job, as if after_s seconds from now."""
    with S() as db:
        asyncio.run(runner.resend_once(db, t, now() + timedelta(seconds=after_s)))


def sent(t):
    return [data for _, data, _ in t.sent]


@pytest.mark.parametrize("act,command", [(cut, CUT), (restore, ON)])
def test_an_unanswered_command_is_sent_again_until_answered(env, tracker, act, command):
    c, h, S = env
    act(c, h, fitted(c, h, S))
    go(S, tracker, 5)
    assert sent(tracker) == [command]  # the tracker gets a moment to answer
    go(S, tracker, 20)
    go(S, tracker, 25)
    assert sent(tracker) == [command] * 2
    go(S, tracker, 40)
    assert sent(tracker) == [command] * 3
    assert [q for *_, q in tracker.sent[1:]] == [False, False]  # copies never pile up in Traccar
    tracker.reply("DOUT1:1 Timeout:INFINITY Speed:10" if act is cut else "DOUT1:0 Timeout:INFINITY")
    go(S, tracker, 60)
    assert len(tracker.sent) == 3
    assert live(c, h)["state"] == ("cut" if act is cut else "on")  # settled without anyone watching the map


def test_a_cut_off_is_dropped_once_the_vehicle_has_moved(env, tracker):
    c, h, S = env
    cut(c, h, fitted(c, h, S))
    still = tracker.rows
    tracker.rows = [tracker.fix(3, 60)]
    go(S, tracker, 20)
    e = live(c, h)
    assert e["state"] == "cut_unconfirmed" and "moved" in e["problem"] and e["trying"] is False
    tracker.rows = still  # parked again, somewhere the person who pressed the button hasn't seen
    go(S, tracker, 60)
    assert sent(tracker) == [CUT]
    tracker.reply("DOUT1:1")
    assert live(c, h)["state"] == "cut"  # the first one may have arrived after all


def test_a_cut_off_waits_while_there_is_no_gps(env, tracker):
    c, h, S = env
    cut(c, h, fitted(c, h, S))
    tracker.rows[0]["valid"] = False
    go(S, tracker, 20)
    assert sent(tracker) == [CUT] and live(c, h)["trying"] is True
    tracker.rows[0]["valid"] = True
    go(S, tracker, 40)
    assert sent(tracker) == [CUT] * 2


def test_a_cut_off_is_given_up_after_ten_minutes(env, tracker):
    c, h, S = env
    cut(c, h, fitted(c, h, S))
    assert live(c, h)["trying"] is True
    later(S, 11)
    go(S, tracker)
    e = live(c, h)
    assert sent(tracker) == [CUT] and e["state"] == "cut_unconfirmed" and e["trying"] is False


def test_turning_it_back_on_is_not_given_up(env, tracker):
    c, h, S = env
    restore(c, h, fitted(c, h, S))
    tracker.rows = [tracker.fix(3, 60)]
    later(S, 60)
    go(S, tracker)
    go(S, tracker, 30)
    assert sent(tracker) == [ON] * 2  # slower by now
    go(S, tracker, 70)
    assert sent(tracker) == [ON] * 2  # and only when the tracker has been heard since
    tracker.seen = now() + timedelta(seconds=71)
    go(S, tracker, 75)
    assert sent(tracker) == [ON] * 3 and live(c, h)["trying"] is True


def test_a_newer_command_replaces_the_one_being_repeated(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    cut(c, h, vid)
    restore(c, h, vid)
    go(S, tracker, 20)
    assert sent(tracker) == [CUT, ON, ON]


def test_turning_it_on_during_the_parked_check_wins(env, tracker, monkeypatch):
    """The dangerous order: a cut-off sent again just after someone turned the engine back on."""
    c, h, S = env
    vid = fitted(c, h, S)
    cut(c, h, vid)
    checked = tracker.position_history

    async def meanwhile(*a):
        await asyncio.to_thread(restore, c, h, vid)
        return await checked(*a)
    monkeypatch.setattr(tracker, "position_history", meanwhile)
    go(S, tracker, 20)
    assert sent(tracker) == [CUT, ON]


def test_an_answer_read_by_the_map_stops_the_repeat(env, tracker, monkeypatch):
    c, h, S = env
    vid = fitted(c, h, S)
    cut(c, h, vid)
    checked = tracker.position_history

    async def meanwhile(*a):
        tracker.reply("DOUT1:1")
        await asyncio.to_thread(live, c, h)
        return await checked(*a)
    monkeypatch.setattr(tracker, "position_history", meanwhile)
    go(S, tracker, 20)
    assert sent(tracker) == [CUT]


def test_a_refused_command_is_not_repeated(env, tracker):
    c, h, S = env
    cut(c, h, fitted(c, h, S))
    tracker.reply("DOUT1:SCENARIO")
    go(S, tracker, 20)
    go(S, tracker, 40)
    assert sent(tracker) == [CUT]


def test_nothing_is_asked_of_traccar_when_no_command_waits(env, tracker, monkeypatch):
    c, h, S = env
    fitted(c, h, S)

    async def no(*a, **k):
        raise AssertionError("asked")
    for name in ("devices", "positions", "events", "send_command"):
        monkeypatch.setattr(tracker, name, no)
    go(S, tracker)


def test_a_tracker_that_is_not_connected_is_tried_again(env, tracker):
    c, h, S = env
    tracker.queue_only = True
    restore(c, h, fitted(c, h, S))
    assert live(c, h)["state"] == "restore_queued"
    tracker.error = TraccarError("Traccar error 400")
    go(S, tracker, 20)
    assert live(c, h)["state"] == "restore_queued"
    tracker.error, tracker.queue_only = None, False
    go(S, tracker, 40)
    assert sent(tracker) == [ON] * 2 and live(c, h)["state"] == "restoring"


def test_not_after_the_tracker_was_taken_off_the_vehicle(env, tracker):
    c, h, S = env
    vid = fitted(c, h, S)
    cut(c, h, vid)
    with S() as db:
        db.get(Vehicle, uuid.UUID(vid)).traccar_device_id = DEV + 1
        db.commit()
    go(S, tracker, 20)
    assert sent(tracker) == [CUT]


def test_turning_it_on_waits_for_a_repeat_already_going_out(env, tracker, monkeypatch):
    """So the tracker gets them in that order, and the engine ends up on."""
    c, h, S = env
    vid = uuid.UUID(fitted(c, h, S))
    cut(c, h, str(vid))
    order = []

    async def slow(dev, data, queue=True):
        await asyncio.sleep(0.05)
        order.append(data)
        return "sent"

    async def now_on(*a):
        order.append(ON)
    monkeypatch.setattr(tracker, "send_command", slow)
    monkeypatch.setattr(engine_api, "_send_now", now_on)

    async def both(db):
        v, command = db.get(Vehicle, vid), db.scalar(select(EngineCommand))
        again = asyncio.create_task(engine_api.send_again(db, tracker, v, command))
        await asyncio.sleep(0.01)
        await engine_api._send(db, tracker, None, v, "restore")
        await again
    with S() as db:
        asyncio.run(both(db))
    assert order == [CUT, ON]
