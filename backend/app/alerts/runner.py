"""The background speed and zone check. Every POLL_SECONDS it reads each watched vehicle's new positions from Traccar,
runs them through the speeding rule, and records alerts and sends emails. Where it got to is kept in
speed_watch, so a restart never repeats an alert or an email."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.alerts.mailer import send_email_async
from app.alerts.speeding import WatchState, evaluate
from app.core.config import get_settings
from app.alerts.zone_runner import check_vehicle_zones
from app.models import Alert, Organization, SpeedWatch, Vehicle, VehicleZone
from app.traccar.client import TraccarClient, TraccarError
from app.traccar.normalise import normalise_position

log = logging.getLogger("intrafleet.alerts")
POLL_SECONDS = 30
FIRST_LOOK_BACK = timedelta(minutes=2)  # first check for a vehicle: don't alert on old history
MAX_LOOK_BACK = timedelta(hours=1)      # after a long gap (tracker off, server down), catch up at most this far


def _utc(t: datetime | None) -> datetime | None:
    return t if t is None or t.tzinfo else t.replace(tzinfo=timezone.utc)


def _describe(v: Vehicle, org: Organization, top: float, limit: float, at: datetime, place: str) -> str:
    local = at.astimezone(ZoneInfo(org.timezone or "UTC")).strftime("%H:%M on %d %b %Y")
    who = f"{v.registration} ({v.name})" if v.name else v.registration
    return f"{who} reached {top:.0f} km/h, over its {limit:.0f} km/h limit, at {local} near {place}."


async def _check_vehicle(db: Session, client: TraccarClient, v: Vehicle, now: datetime, send) -> int:
    """Check one vehicle; returns 1 if it raised a new alert."""
    created = 0
    watch = db.get(SpeedWatch, v.id) or SpeedWatch(vehicle_id=v.id, over_streak=0)
    checked = _utc(watch.checked_until)
    start = max(checked or now - FIRST_LOOK_BACK, now - MAX_LOOK_BACK)
    if v.tracker_assigned_at is not None:
        start = max(start, _utc(v.tracker_assigned_at))
    try:
        rows = await client.route([v.traccar_device_id], start, now)
    except TraccarError as e:
        log.warning("Speed check skipped for %s: %s", v.registration, e)
        return 0
    positions = [p for p in map(normalise_position, rows)
                 if p and p.device_id == v.traccar_device_id and p.fix_time is not None
                 and p.fix_time >= start and (checked is None or p.fix_time > checked)]
    open_alert = db.get(Alert, watch.open_alert_id) if watch.open_alert_id else None
    state = WatchState(over_streak=watch.over_streak or 0, open=open_alert is not None,
                       last_ended_at=_utc(watch.last_ended_at), top_speed_kmh=(open_alert.top_speed_kmh or 0.0) if open_alert else 0.0)
    state, events = evaluate(state, positions, float(v.speed_limit_kmh))
    org = db.get(Organization, v.organization_id)
    to_email: list[tuple[Alert, str, str]] = []
    for e in events:
        p = e.position
        place = p.address or f"{p.lat:.5f}, {p.lon:.5f}"
        if e.kind == "start":
            open_alert = Alert(organization_id=v.organization_id, vehicle_id=v.id, kind="speeding", severity="warning",
                               status="open", dedupe_key=f"speeding:{v.id}:{p.fix_time.isoformat()}",
                               started_at=p.fix_time, top_speed_kmh=e.top_speed_kmh, limit_kmh=float(v.speed_limit_kmh),
                               lat=p.lat, lon=p.lon,
                               description=_describe(v, org, e.top_speed_kmh, v.speed_limit_kmh, p.fix_time, place))
            db.add(open_alert); db.flush()
            created = 1
            subject = f"Speeding: {v.registration} at {e.top_speed_kmh:.0f} km/h"
            body = (f"{open_alert.description}\n\nSee all alerts: {get_settings().app_url.rstrip('/')}/dashboard/alerts\n\n"
                    "You get this email because you're on this vehicle's speed alert list in Intrafleet.")
            to_email.append((open_alert, subject, body))
        elif e.kind == "update" and open_alert is not None:
            open_alert.top_speed_kmh = e.top_speed_kmh
            open_alert.description = _describe(v, org, e.top_speed_kmh, v.speed_limit_kmh,
                                               _utc(open_alert.started_at) or p.fix_time, place)
        elif e.kind == "end":
            open_alert = None
    watch.over_streak, watch.last_ended_at = state.over_streak, state.last_ended_at
    watch.open_alert_id = open_alert.id if state.open and open_alert is not None else None
    watch.checked_until = max((p.fix_time for p in positions), default=checked or start)
    db.add(watch)
    db.commit()  # recorded before emailing: a crash mid-send never repeats the alert
    for alert, subject, body in to_email:
        alert.email_status = await send(list(v.alert_emails or []), subject, body)
        db.commit()
    return created


async def check_once(db: Session, client: TraccarClient, now: datetime, send=send_email_async) -> int:
    """One pass over every watched vehicle; returns how many new alerts it raised."""
    created = 0
    # an episode left open on a vehicle whose limit was cleared (or that was deleted) ends here
    for w in db.scalars(select(SpeedWatch).where(SpeedWatch.open_alert_id.is_not(None))).all():
        v = db.get(Vehicle, w.vehicle_id)
        if v is None or v.deleted_at is not None or v.speed_limit_kmh is None or v.traccar_device_id is None:
            w.open_alert_id, w.over_streak, w.last_ended_at = None, 0, now
    db.commit()

    vehicles = db.scalars(select(Vehicle).where(Vehicle.deleted_at.is_(None), Vehicle.traccar_device_id.is_not(None),
                                                Vehicle.speed_limit_kmh.is_not(None))).all()
    for v in vehicles:
        try:
            created += await _check_vehicle(db, client, v, now, send)
        except Exception:  # one vehicle's bad data must not stop the checks for every vehicle after it
            db.rollback()  # first: after a failed save, not even the registration can be read
            log.exception("Speed check failed for %s", v.registration)

    zoned = db.scalars(select(Vehicle).where(Vehicle.deleted_at.is_(None), Vehicle.traccar_device_id.is_not(None),
                                             Vehicle.id.in_(select(VehicleZone.vehicle_id)))).all()
    for v in zoned:
        try:
            created += await check_vehicle_zones(db, client, v, now, send, first_look_back=FIRST_LOOK_BACK,
                                                 max_look_back=MAX_LOOK_BACK, utc=_utc)
        except Exception:  # same rule: one vehicle's bad data must not stop the others
            db.rollback()  # first: after a failed save, not even the registration can be read
            log.exception("Zone check failed for %s", v.registration)
    return created


async def run_forever() -> None:
    """Started with the backend (see app.main). Errors are logged and the next pass tries again."""
    from app.db import SessionLocal
    while True:
        client = TraccarClient()
        try:
            with SessionLocal() as db:
                await check_once(db, client, datetime.now(timezone.utc))
        except Exception:  # never let one bad pass stop alerts for good
            log.exception("Speed check failed")
        finally:
            await client.aclose()
        await asyncio.sleep(POLL_SECONDS)
