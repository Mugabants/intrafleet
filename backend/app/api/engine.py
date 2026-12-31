"""Cutting off a vehicle's engine, and letting it start again, through a relay on its tracker. Fleet managers and up,
and only on vehicles where an Intrafleet admin has marked the relay as fitted."""
from __future__ import annotations

import asyncio
import logging
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, tenant
from app.api.records import EDITOR, _owned, to_utc
from app.core.config import get_settings
from app.db import get_db
from app.engine import rules
from app.models import EngineCommand, User, Vehicle
from app.traccar.client import TraccarClient, TraccarError
from app.traccar.normalise import normalise_position, parse_ts

log = logging.getLogger(__name__)
router = APIRouter(tags=["engine"])

ANSWER_TIME = timedelta(minutes=2)  # after this without an answer the app says so; a late one still counts
LISTEN_FOR = timedelta(days=7)
SHOW_PROBLEM = timedelta(minutes=10)
TRY_CUT_FOR = timedelta(minutes=10)  # how long engine.runner repeats a cut-off that isn't answered
WAITING = ("sent", "queued")
NOT_FITTED = "Engine cut-off isn't fitted on this vehicle."
NOT_CONNECTED = "The tracker isn't connected right now, so nothing was sent. Try again in a few minutes."
STILL_CUT = "This vehicle's engine is cut off, or may be. Turn it back on and wait for the tracker to confirm first."


_sending: dict[uuid.UUID, asyncio.Lock] = defaultdict(asyncio.Lock)


def sending(vehicle_id: uuid.UUID) -> asyncio.Lock:
    """Held while a command goes out, so a repeated cut-off can't overtake someone turning the engine back on.
    It works because there is one backend process."""
    return _sending[vehicle_id]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _commands(db: Session, v: Vehicle) -> list[EngineCommand]:
    """The newest commands to the tracker now on this vehicle, newest first."""
    return list(db.scalars(select(EngineCommand).where(EngineCommand.vehicle_id == v.id,
                                                       EngineCommand.device_id == v.traccar_device_id)
                           .order_by(EngineCommand.created_at.desc()).limit(20)))


def _standing(commands: list[EngineCommand]) -> EngineCommand | None:
    """The command that decides the engine's state: the newest one that wasn't refused."""
    return next((c for c in commands if c.status != "refused"), None)


def standing(db: Session, v: Vehicle) -> EngineCommand | None:
    return _standing(_commands(db, v))


def _trying(c: EngineCommand | None) -> bool:
    """Whether engine.runner is still repeating this command."""
    return (c is not None and c.status in WAITING
            and _now() - to_utc(c.created_at) < (TRY_CUT_FOR if c.action == "cut" else LISTEN_FOR))


def _state(c: EngineCommand | None) -> str:
    if c is None:
        return "on"
    if c.status == "confirmed":
        return "cut" if c.action == "cut" else "on"
    if c.status == "queued":
        return "restore_queued"
    waiting = c.status == "sent" and _now() - to_utc(c.created_at) < ANSWER_TIME
    if c.action == "cut":
        return "cutting" if waiting else "cut_unconfirmed"
    return "restoring" if waiting else "restore_unconfirmed"


def engine_view(db: Session, v: Vehicle) -> dict | None:
    """What the app shows about this vehicle's engine. None where no relay is fitted."""
    if not v.engine_cutoff_fitted or v.traccar_device_id is None:
        return None
    commands = _commands(db, v)
    c = _standing(commands)
    newest = commands[0] if commands else None
    say_why = newest is not None and (newest.status == "unanswered" or (
        newest.status == "refused" and _now() - to_utc(newest.created_at) < SHOW_PROBLEM))
    user = db.get(User, c.user_id) if c else None
    return {"state": _state(c), "by": user.full_name if user else None,
            "at": to_utc(c.created_at).isoformat() if c else None, "problem": newest.problem if say_why else None,
            "trying": _trying(c)}


def refuse_while_cut(db: Session, v: Vehicle) -> None:
    """Taking the tracker away from a vehicle that is cut off would leave no way to start it again."""
    if v.engine_cutoff_fitted and _state(_standing(_commands(db, v))) != "on":
        raise HTTPException(409, STILL_CUT)


async def settle(db: Session, client: TraccarClient, vehicles: list[Vehicle]) -> None:
    """Read the trackers' answers to commands that are still waiting for one. Never raises: the live map uses it."""
    for v in vehicles:
        if not v.engine_cutoff_fitted or v.traccar_device_id is None:
            continue
        c = _standing(_commands(db, v))
        if c is None or c.status == "confirmed" or _now() - to_utc(c.created_at) > LISTEN_FOR:
            continue
        sent = to_utc(c.created_at)
        try:
            events = await client.events([v.traccar_device_id], sent, _now() + timedelta(minutes=1), ["commandResult"])
        except TraccarError as e:
            log.warning("Couldn't read the tracker's answer: %s", e)
            continue
        answers = sorted((at, str((e.get("attributes") or {}).get("result") or "")) for e in events
                         if (at := parse_ts(e.get("eventTime"))) is not None and at >= sent)
        for at, text in answers:
            read = rules.read_reply(c.action, text)
            if read is not None:
                c.status, c.problem = read
                c.answered_at = at
                db.commit()
                break


def _vehicle(db: Session, vehicle_id: uuid.UUID, p: Principal) -> Vehicle:
    v = _owned(db, Vehicle, vehicle_id, p, "Vehicle")
    if not v.engine_cutoff_fitted or v.traccar_device_id is None or get_settings().demo_mode:
        raise HTTPException(409, NOT_FITTED)
    return v


async def cut_refusal(client: TraccarClient, v: Vehicle) -> str | None:
    """Why this vehicle's engine may not be cut off right now, going by its latest positions."""
    since = to_utc(v.tracker_assigned_at) or datetime.min.replace(tzinfo=timezone.utc)
    pos = next((x for x in map(normalise_position, await client.positions([v.traccar_device_id]))
                if x and x.device_id == v.traccar_device_id and x.fix_time and x.fix_time >= since), None)
    now = _now()
    rows = await client.position_history(pos.device_id, rules.history_start(pos, now), now) if pos else []
    return rules.why_not(pos, [x for x in map(normalise_position, rows) if x], now)


async def send_again(db: Session, client: TraccarClient, v: Vehicle, c: EngineCommand) -> None:
    """Repeat a command, unless it was answered or replaced by a newer one in the meantime."""
    async with sending(v.id):
        db.refresh(c)
        newest = standing(db, v)
        if c.status not in WAITING or newest is None or newest.id != c.id:
            return
        try:
            await client.send_command(v.traccar_device_id, rules.COMMAND[c.action], queue=False)
        except TraccarError as e:
            if not e.maybe_sent:
                return  # not connected
        if c.status == "queued":
            c.status = "sent"
            db.commit()


async def _send(db: Session, client: TraccarClient, p: Principal, v: Vehicle, action: str) -> dict:
    async with sending(v.id):
        return await _send_now(db, client, p, v, action)


async def _send_now(db: Session, client: TraccarClient, p: Principal, v: Vehicle, action: str) -> dict:
    # recorded before sending: whatever happens next, it's known who asked for what
    c = EngineCommand(organization_id=v.organization_id, vehicle_id=v.id, device_id=v.traccar_device_id,
                      user_id=p.user_id, action=action, status="sent")
    db.add(c)
    audit(db, p, f"engine_{action}", "vehicle", str(v.id))
    db.commit()
    try:
        # a cut-off kept for later could arrive while the vehicle is being driven, so it goes now or not at all
        sent = await client.send_command(v.traccar_device_id, rules.COMMAND[action], queue=action == "restore")
    except TraccarError as e:
        if not e.maybe_sent:
            c.status, c.problem = "refused", NOT_CONNECTED
            db.commit()
            raise HTTPException(409, NOT_CONNECTED)
    else:
        if sent == "queued" and action == "restore":
            c.status = "queued"
            db.commit()
    return engine_view(db, v)


@router.post("/vehicles/{vehicle_id}/engine/cut")
async def cut_engine(vehicle_id: uuid.UUID, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    v = _vehicle(db, vehicle_id, p)
    client = TraccarClient()
    try:
        try:
            reason = await cut_refusal(client, v)
        except TraccarError as e:
            raise HTTPException(502, str(e))
        if reason:
            raise HTTPException(409, reason)
        return await _send(db, client, p, v, "cut")
    finally:
        await client.aclose()


@router.post("/vehicles/{vehicle_id}/engine/restore")
async def restore_engine(vehicle_id: uuid.UUID, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    """Always allowed, and kept for a tracker that isn't connected: nobody should be left stranded."""
    v = _vehicle(db, vehicle_id, p)
    client = TraccarClient()
    try:
        return await _send(db, client, p, v, "restore")
    finally:
        await client.aclose()
