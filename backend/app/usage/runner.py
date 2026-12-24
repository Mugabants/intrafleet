"""Keeps vehicle_days up to date: each vehicle's distance, driving time and top speed per day, per driver.

Adding up a month of positions on every page view would be far too slow, so the finished days are kept. Every
POLL_SECONDS today is worked out afresh. The last SETTLE_DAYS are redone every hour, because a tracker that was
out of coverage sends its stored positions later. A day is always replaced, never added to, so nothing counts twice."""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import DriverAssignment, Organization, UsageWatch, Vehicle, VehicleDay
from app.traccar.client import TraccarClient, TraccarError
from app.traccar.normalise import normalise_position
from app.usage.tracks import Segment, segments, totals

log = logging.getLogger("intrafleet.usage")
POLL_SECONDS = 120
SETTLE_DAYS = 7
RECHECK = timedelta(hours=1)
CATCH_UP_DAYS = 31  # most past days worked out for one vehicle in one pass


def utc(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def org_zone(org: Organization | None) -> ZoneInfo:
    return ZoneInfo((org.timezone if org else None) or "UTC")


def day_bounds(day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """The day's first moment and the next day's, in UTC."""
    start, end = (datetime.combine(d, time(), tz).astimezone(timezone.utc) for d in (day, day + timedelta(days=1)))
    return start, end


def tracked_since(v: Vehicle) -> datetime:
    """A tracker's history from before this vehicle had it belongs to whoever had it then."""
    return utc(v.tracker_assigned_at or v.created_at)


def _driver_at(assignments: list[DriverAssignment], at: datetime) -> uuid.UUID | None:
    return next((a.driver_id for a in assignments
                 if utc(a.started_at) <= at and (a.ended_at is None or at < utc(a.ended_at))), None)


async def _update_day(db: Session, client: TraccarClient, v: Vehicle, day: date, tz: ZoneInfo, now: datetime,
                      assignments: list[DriverAssignment]) -> None:
    day_start, day_end = day_bounds(day, tz)
    start, end = max(day_start, tracked_since(v)), min(day_end, now)
    if start >= end:
        return
    rows = await client.route([v.traccar_device_id], start, end)
    history = [p for p in map(normalise_position, rows)
               if p and p.device_id == v.traccar_device_id and p.fix_time is not None and start <= p.fix_time < day_end]
    by_driver: dict[uuid.UUID | None, list[Segment]] = {}
    for s in segments(history):
        by_driver.setdefault(_driver_at(assignments, s.b.fix_time), []).append(s)
    db.execute(delete(VehicleDay).where(VehicleDay.vehicle_id == v.id, VehicleDay.day == day,
                                        VehicleDay.device_id == v.traccar_device_id))
    for driver_id, segs in by_driver.items():
        t = totals(segs)
        db.add(VehicleDay(organization_id=v.organization_id, vehicle_id=v.id, driver_id=driver_id,
                          device_id=v.traccar_device_id, day=day, distance_km=t.distance_km, timed_km=t.timed_km,
                          moving_seconds=t.moving_seconds, top_speed_kmh=t.top_speed_kmh, top_speed_at=t.top_speed_at))


async def _update_vehicle(db: Session, client: TraccarClient, v: Vehicle, now: datetime) -> None:
    tz = org_zone(db.get(Organization, v.organization_id))
    today, first_day = now.astimezone(tz).date(), tracked_since(v).astimezone(tz).date()
    watch = db.get(UsageWatch, v.id)
    if watch is None:
        watch = UsageWatch(vehicle_id=v.id, device_id=v.traccar_device_id, settled_until=first_day)
        db.add(watch)
    if watch.device_id != v.traccar_device_id:
        watch.device_id, watch.settled_until, watch.rechecked_at = v.traccar_device_id, first_day, None
    first = max(watch.settled_until, first_day)
    settled = today - timedelta(days=SETTLE_DAYS)
    behind = first < settled
    past: list[date] = []
    if behind or watch.rechecked_at is None or now - utc(watch.rechecked_at) >= RECHECK:
        past = [first + timedelta(days=i) for i in range(min((today - first).days, CATCH_UP_DAYS))]
    assignments = list(db.scalars(select(DriverAssignment).where(DriverAssignment.vehicle_id == v.id)
                                  .order_by(DriverAssignment.started_at.desc())))
    for day in (today, *past):  # today first: it is what people look at while an old history is caught up
        await _update_day(db, client, v, day, tz, now, assignments)
    if past:
        watch.settled_until = max(first, min(past[-1] + timedelta(days=1), settled))
        watch.rechecked_at = now
    watch.updated_at = now
    db.commit()


async def update_once(db: Session, client: TraccarClient, now: datetime) -> None:
    """One pass over every vehicle with a tracker."""
    vehicles = db.scalars(select(Vehicle).where(Vehicle.deleted_at.is_(None),
                                                Vehicle.traccar_device_id.is_not(None))).all()
    for v in vehicles:
        registration = v.registration
        try:
            await _update_vehicle(db, client, v, now)
        except TraccarError as e:
            log.warning("Daily distance skipped for %s: %s", registration, e)
            db.rollback()
        except Exception:  # one vehicle's bad data must not stop the others
            log.exception("Daily distance failed for %s", registration)
            db.rollback()


async def run_forever() -> None:
    """Started with the backend (see app.main). Errors are logged and the next pass tries again."""
    from app.db import SessionLocal
    while True:
        client = TraccarClient()
        try:
            with SessionLocal() as db:
                await update_once(db, client, datetime.now(timezone.utc))
        except Exception:  # never let one bad pass stop the figures for good
            log.exception("Daily distance failed")
        finally:
            await client.aclose()
        await asyncio.sleep(POLL_SECONDS)
