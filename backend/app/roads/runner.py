"""Keeps vehicle_roads up to date: the last road each vehicle drove on, so it is there while the vehicle is parked.

Every POLL_SECONDS each vehicle that has reported since the last pass is followed on from where it was last on a
named road. A vehicle seen for the first time is looked back on, a day at a time, until a road is found."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Vehicle, VehicleRoad
from app.roads.last_road import LastRoad, follow
from app.roads.lookup import load_roads
from app.traccar.client import TraccarClient, TraccarError
from app.traccar.normalise import NormPosition, normalise_position
from app.usage.runner import tracked_since, utc

log = logging.getLogger("intrafleet.roads")
POLL_SECONDS = 60
OVERLAP = timedelta(minutes=2)    # to tell driving from GPS drift, the moments before count too
LATE = timedelta(days=1)          # positions a tracker stored while out of coverage may arrive this much later
LOOK_BACK_DAYS = 14


def last_road(row: VehicleRoad | None, v: Vehicle) -> LastRoad | None:
    """What was saved for this vehicle, unless it was with another tracker or before it got this one."""
    if (row is None or row.name is None or row.at is None or row.device_id != v.traccar_device_id
            or utc(row.at) < tracked_since(v)):
        return None
    return LastRoad(row.name, utc(row.at), row.lat, row.lon, bool(row.left_it))


async def _history(client: TraccarClient, v: Vehicle, start: datetime, end: datetime) -> list[NormPosition]:
    rows = await client.route([v.traccar_device_id], start, end)
    return [p for p in map(normalise_position, rows)
            if p and p.device_id == v.traccar_device_id and p.fix_time is not None and start <= p.fix_time]


async def _update_vehicle(db: Session, client: TraccarClient, v: Vehicle, latest: datetime, now: datetime) -> None:
    since, roads = tracked_since(v), load_roads()
    row = db.get(VehicleRoad, v.id)
    fresh = row is None or row.device_id != v.traccar_device_id or row.seen_until is None or utc(row.seen_until) < since
    if not fresh and utc(row.seen_until) >= latest:
        return  # nothing reported since the last pass
    end = max(now, latest) + timedelta(seconds=1)
    if fresh:
        found, day_end = None, end
        for _ in range(LOOK_BACK_DAYS):
            start = max(day_end - timedelta(days=1), since)
            # the overlap keeps a drive that crosses from one day into the next in one piece
            found = follow(None, await _history(client, v, max(start - OVERLAP, since), day_end), roads)
            if found or start <= since:
                break
            day_end = start
    else:
        before = last_road(row, v)
        start = max(before.at if before else since, utc(row.seen_until) - LATE)
        found = follow(before, await _history(client, v, max(start - OVERLAP, since), end), roads)
    row = row or VehicleRoad(vehicle_id=v.id)
    row.device_id, row.seen_until = v.traccar_device_id, latest
    row.name, row.at, row.lat, row.lon, row.left_it = (
        (found.name, found.at, found.lat, found.lon, found.left) if found else (None, None, None, None, False))
    db.add(row)
    db.commit()


async def update_once(db: Session, client: TraccarClient, now: datetime) -> None:
    """One pass over every vehicle with a tracker."""
    vehicles = db.scalars(select(Vehicle).where(Vehicle.deleted_at.is_(None),
                                                Vehicle.traccar_device_id.is_not(None))).all()
    if not vehicles:
        return
    try:
        fixes = [p for p in map(normalise_position, await client.positions([v.traccar_device_id for v in vehicles]))
                 if p and p.fix_time is not None]
    except TraccarError as e:
        log.warning("Last roads skipped: %s", e)
        return
    latest = {p.device_id: p.fix_time for p in fixes}
    for v in vehicles:
        registration, at = v.registration, latest.get(v.traccar_device_id)
        if at is None or at < tracked_since(v):
            continue
        try:
            await _update_vehicle(db, client, v, at, now)
        except TraccarError as e:
            log.warning("Last road skipped for %s: %s", registration, e)
            db.rollback()
        except Exception:  # one vehicle's bad data must not stop the others
            log.exception("Last road failed for %s", registration)
            db.rollback()


async def run_forever() -> None:
    """Started with the backend (see app.main). Errors are logged and the next pass tries again."""
    from app.db import SessionLocal
    while True:
        client = TraccarClient()
        try:
            with SessionLocal() as db:
                await update_once(db, client, datetime.now(timezone.utc))
        except Exception:  # never let one bad pass stop it for good
            log.exception("Last roads failed")
        finally:
            await client.aclose()
        await asyncio.sleep(POLL_SECONDS)
