"""Sends an engine command again until the tracker answers. Over UDP a command can get lost, and Traccar sends it once.

A cut-off is sent again for TRY_CUT_FOR, and only after checking each time that the vehicle still stands. Once it has
moved, the cut-off is dropped: it was meant for where the vehicle stood. Turning an engine back on is always safe, so
that goes on until it is answered."""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.engine import LISTEN_FOR, TRY_CUT_FOR, WAITING, cut_refusal, send_again, settle, standing
from app.api.records import to_utc
from app.engine import rules
from app.models import EngineCommand, Vehicle
from app.traccar.client import TraccarClient, TraccarError
from app.traccar.normalise import parse_ts

log = logging.getLogger("intrafleet.engine")
POLL_SECONDS = 5
AGAIN_AFTER = timedelta(seconds=15)  # answers have taken up to 7 seconds
OFTEN_FOR = timedelta(minutes=10)
SELDOM = timedelta(minutes=1)        # after that, and only once the tracker has been heard again
MOVED = "The vehicle moved before the tracker answered, so the app stopped trying."

last_try: dict[uuid.UUID, datetime] = {}  # by command; after a restart, the time it was first sent counts


def _due(c: EngineCommand, now: datetime, heard: datetime | None) -> bool:
    tried = last_try.get(c.id, to_utc(c.created_at))
    if now - to_utc(c.created_at) < OFTEN_FOR:
        return now - tried >= AGAIN_AFTER
    return now - tried >= SELDOM and heard is not None and heard > tried


async def _follow_up(db: Session, client: TraccarClient, v: Vehicle, c: EngineCommand, now: datetime,
                     heard: datetime | None) -> None:
    await settle(db, client, [v])
    if c.status not in WAITING:
        return
    if c.action == "cut" and now - to_utc(c.created_at) >= TRY_CUT_FOR:
        c.status = "unanswered"
        db.commit()
        return
    if not _due(c, now, heard):
        return
    last_try[c.id] = now
    if c.action == "cut":
        reason = await cut_refusal(client, v)
        if reason in rules.MOVED:
            db.refresh(c)
            if c.status in WAITING:
                c.status, c.problem = "unanswered", MOVED
                db.commit()
            return
        if reason:
            return
    await send_again(db, client, v, c)


async def resend_once(db: Session, client: TraccarClient, now: datetime) -> None:
    """One pass over the vehicles whose tracker hasn't answered yet."""
    vehicles = db.scalars(select(Vehicle).where(
        Vehicle.deleted_at.is_(None), Vehicle.engine_cutoff_fitted.is_(True),
        Vehicle.id.in_(select(EngineCommand.vehicle_id).where(EngineCommand.status.in_(WAITING),
                                                              EngineCommand.created_at > now - LISTEN_FOR)))).all()
    waiting = [(v, c) for v in vehicles if (c := standing(db, v)) is not None and c.status in WAITING
               and now - to_utc(c.created_at) < LISTEN_FOR]
    for old in last_try.keys() - {c.id for _, c in waiting}:
        del last_try[old]
    if not waiting:
        return
    try:
        heard = {d["id"]: parse_ts(d.get("lastUpdate")) for d in await client.devices()}
    except TraccarError as e:
        log.warning("Engine commands not repeated: %s", e)
        return
    for v, c in waiting:
        try:
            await _follow_up(db, client, v, c, now, heard.get(v.traccar_device_id))
        except TraccarError as e:
            log.warning("Engine command not repeated: %s", e)
            db.rollback()
        except Exception:  # one vehicle's trouble must not hold up the others
            log.exception("Repeating an engine command failed")
            db.rollback()


async def run_forever() -> None:
    """Started with the backend (see app.main). Errors are logged and the next pass tries again."""
    from app.db import SessionLocal
    while True:
        client = TraccarClient()
        try:
            with SessionLocal() as db:
                await resend_once(db, client, datetime.now(timezone.utc))
        except Exception:  # never let one bad pass stop it for good
            log.exception("Repeating engine commands failed")
        finally:
            await client.aclose()
        await asyncio.sleep(POLL_SECONDS)
