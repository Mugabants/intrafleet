"""Distance and speed per vehicle and driver over any period, and the recorded path of a day to replay.
The figures come from vehicle_days (see app.usage.runner); only the replay asks Traccar."""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import Principal, tenant
from app.core.config import get_settings
from app.db import get_db
from app.models import Driver, Organization, UsageWatch, Vehicle, VehicleDay
from app.traccar.client import TraccarClient, TraccarError
from app.traccar.normalise import normalise_position
from app.usage.runner import RECHECK, day_bounds, org_zone, tracked_since, utc
from app.usage.saved import Saved
from app.usage.tracks import MIN_DRIVE_KM, Totals, drives

router = APIRouter(tags=["usage"])

# The drives of finished days, as JSON text: a day of thousands of positions takes about half a second to fetch and work
# out. Kept no longer than the daily figures go without a recheck, so positions a tracker sends late show up in both.
_finished_days = Saved(limit=64, seconds=RECHECK.total_seconds())  # a long day is about 250 KB


def _add(rows: list[VehicleDay]) -> Totals:
    top = max((r for r in rows if r.top_speed_kmh is not None), key=lambda r: r.top_speed_kmh, default=None)
    return Totals(sum(r.distance_km for r in rows), sum(r.timed_km for r in rows), sum(r.moving_seconds for r in rows),
                  top.top_speed_kmh if top else None, utc(top.top_speed_at) if top else None)


def _figures(t: Totals) -> dict:
    return {"distance_km": round(t.distance_km, 2), "moving_seconds": round(t.moving_seconds),
            "average_speed_kmh": t.average_speed_kmh, "top_speed_kmh": t.top_speed_kmh,
            "top_speed_at": t.top_speed_at.isoformat() if t.top_speed_at else None}


@router.get("/usage")
def usage(days: int | None = Query(None, ge=1, le=3660), start: date | None = None, end: date | None = None,
          p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    """The last `days` days including today, or start to end (both included), or everything recorded."""
    today = datetime.now(timezone.utc).astimezone(org_zone(db.get(Organization, p.org_id))).date()
    if days is not None:
        start, end = today - timedelta(days=days - 1), today
    elif (start is None) != (end is None):
        raise HTTPException(422, "Give both a start and an end date")
    elif start is not None and start > end:
        raise HTTPException(422, "The start date is after the end date")
    q = select(VehicleDay).where(VehicleDay.organization_id == p.org_id)
    if start is not None:
        q = q.where(VehicleDay.day >= start, VehicleDay.day <= end)
    by_vehicle: dict[uuid.UUID, list[VehicleDay]] = {}
    by_driver: dict[uuid.UUID | None, list[VehicleDay]] = {}
    by_day: dict[date, float] = {}
    for r in db.scalars(q):
        by_vehicle.setdefault(r.vehicle_id, []).append(r)
        by_driver.setdefault(r.driver_id, []).append(r)
        by_day[r.day] = by_day.get(r.day, 0.0) + r.distance_km
    # everyone on file now, plus whoever drove in the period and has been removed since
    vehicles = db.scalars(select(Vehicle).where(Vehicle.organization_id == p.org_id, or_(
        Vehicle.deleted_at.is_(None), Vehicle.id.in_(list(by_vehicle)))).order_by(Vehicle.registration)).all()
    people = db.scalars(select(Driver).where(Driver.organization_id == p.org_id, or_(
        Driver.deleted_at.is_(None), Driver.id.in_([d for d in by_driver if d]))).order_by(Driver.full_name)).all()
    updated = db.scalar(select(func.min(UsageWatch.updated_at)).join(Vehicle, Vehicle.id == UsageWatch.vehicle_id)
                        .where(Vehicle.organization_id == p.org_id, Vehicle.deleted_at.is_(None),
                               Vehicle.traccar_device_id.is_not(None)))
    first_day = db.scalar(select(func.min(VehicleDay.day)).where(VehicleDay.organization_id == p.org_id))
    return {
        "start": start or first_day, "end": end or today,
        "recorded_since": first_day,
        "updated_at": utc(updated).isoformat() if updated else None,
        "distance_km": round(sum(by_day.values()), 2),
        "unassigned_km": round(sum(r.distance_km for r in by_driver.get(None, [])), 2),
        "vehicles": [{"vehicle_id": str(v.id), "registration": v.registration, "name": v.name,
                      "removed": v.deleted_at is not None, "has_tracker": v.traccar_device_id is not None,
                      **_figures(_add(by_vehicle.get(v.id, [])))} for v in vehicles],
        "drivers": [{"driver_id": str(d.id), "name": d.full_name, "removed": d.deleted_at is not None,
                     **_figures(_add(by_driver.get(d.id, [])))} for d in people],
        "days": [{"day": d, "distance_km": round(km, 2)} for d, km in sorted(by_day.items())],
    }


@router.get("/vehicles/{vehicle_id}/replay")
async def replay(vehicle_id: uuid.UUID, day: date | None = None, p: Principal = Depends(tenant()),
                 db: Session = Depends(get_db)):
    """One day's drives with their recorded points as [lon, lat, km/h, unix time, heading]. Without `day`: the last
    day the vehicle was driven. The tracker id comes from our database, never from the request."""
    v = db.scalar(select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.organization_id == p.org_id,
                                        Vehicle.deleted_at.is_(None)))
    if v is None:  # 404 (not 403) for other tenants' ids: no existence leak
        raise HTTPException(404, "Vehicle not found")
    tz = org_zone(db.get(Organization, p.org_id))
    now = datetime.now(timezone.utc)
    tracked = v.traccar_device_id is not None and not get_settings().demo_mode  # demo positions aren't recorded
    driven: list[date] = []
    if tracked:
        since = tracked_since(v)
        # the path of an earlier tracker isn't offered: it may be on another client's vehicle by now
        driven = list(db.scalars(select(VehicleDay.day).where(
            VehicleDay.vehicle_id == v.id, VehicleDay.device_id == v.traccar_device_id,
            VehicleDay.day >= since.astimezone(tz).date())
            .group_by(VehicleDay.day).having(func.sum(VehicleDay.distance_km) >= MIN_DRIVE_KM).order_by(VehicleDay.day)))
    day = day or (driven[-1] if driven else now.astimezone(tz).date())
    out = {"vehicle_id": str(v.id), "registration": v.registration, "has_tracker": tracked, "day": day,
           "driven_days": driven, "drives": []}
    if not tracked:
        return out
    day_start, day_end = day_bounds(day, tz)
    start, end = max(day_start, since), min(day_end, now)
    if start >= end:
        return out
    finished, key = day_end <= now, (v.id, v.traccar_device_id, start, end)
    text = _finished_days.get(key) if finished else None
    if text is None:
        text = json.dumps(await _drives(v.traccar_device_id, start, end, day_end), separators=(",", ":"))
        if finished:
            _finished_days.put(key, text)
    del out["drives"]
    # the drives are JSON already: put them in as they are
    head = json.dumps(jsonable_encoder(out), separators=(",", ":"))
    return Response(f'{head[:-1]},"drives":{text}}}', media_type="application/json")


async def _drives(device_id: int, start: datetime, end: datetime, day_end: datetime) -> list[dict]:
    client = TraccarClient()
    try:
        rows = await client.route([device_id], start, end)
    except TraccarError as e:
        raise HTTPException(502, str(e))
    finally:
        await client.aclose()
    history = [x for x in map(normalise_position, rows)
               if x and x.device_id == device_id and x.fix_time is not None and start <= x.fix_time < day_end]
    return [{
        "start": d.start.isoformat(), "end": d.end.isoformat(), **_figures(d.totals),
        "points": [[round(x.lon, 6), round(x.lat, 6), round(x.speed_kmh, 1), int(x.at.timestamp()), x.course]
                   for x in d.points]} for d in drives(history)]
