"""Trips: dispatch plans a journey, the trip is started and finished (by the office or the driver's
supervisor), and the actual times, odometer readings and delivery results feed Routes and Analytics.
Scoped by principal.org_id like every other record; foreign ids return 404."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, tenant
from app.api.records import EDITOR, _bump_odometer, _iso, _now, _owned, _require, to_utc
from app.core.text import OdometerKm, required_text
from app.db import get_db
from app.models import Driver, Trip, Vehicle

router = APIRouter(tags=["trips"])

TripStatus = Literal["scheduled", "in_progress", "completed", "cancelled"]
_TIMES = ("planned_departure", "planned_arrival", "actual_departure", "actual_arrival")


class TripIn(BaseModel):
    vehicle_id: uuid.UUID
    driver_id: uuid.UUID | None = None
    reference: str | None = Field(default=None, max_length=60)
    origin: required_text(160)
    destination: required_text(160)
    status: TripStatus = "scheduled"
    planned_departure: datetime
    planned_arrival: datetime
    actual_departure: datetime | None = None
    actual_arrival: datetime | None = None
    planned_distance_km: float | None = Field(default=None, ge=0, le=100_000)
    start_odometer_km: OdometerKm | None = None
    end_odometer_km: OdometerKm | None = None
    stops: int = Field(default=0, ge=0, le=10_000)
    delivered: int | None = Field(default=None, ge=0, le=10_000)
    failed: int | None = Field(default=None, ge=0, le=10_000)
    notes: str | None = Field(default=None, max_length=4000)

    _utc = field_validator(*_TIMES)(classmethod(lambda cls, v: to_utc(v)))


class TripPatch(BaseModel):
    vehicle_id: uuid.UUID | None = None
    driver_id: uuid.UUID | None = None
    reference: str | None = Field(default=None, max_length=60)
    origin: required_text(160) | None = None
    destination: required_text(160) | None = None
    status: TripStatus | None = None
    planned_departure: datetime | None = None
    planned_arrival: datetime | None = None
    actual_departure: datetime | None = None
    actual_arrival: datetime | None = None
    planned_distance_km: float | None = Field(default=None, ge=0, le=100_000)
    start_odometer_km: OdometerKm | None = None
    end_odometer_km: OdometerKm | None = None
    stops: int | None = Field(default=None, ge=0, le=10_000)
    delivered: int | None = Field(default=None, ge=0, le=10_000)
    failed: int | None = Field(default=None, ge=0, le=10_000)
    notes: str | None = Field(default=None, max_length=4000)

    _utc = field_validator(*_TIMES)(classmethod(lambda cls, v: to_utc(v)))


class StartIn(BaseModel):
    at: datetime | None = None
    odometer_km: OdometerKm | None = None

    _utc = field_validator("at")(classmethod(lambda cls, v: to_utc(v)))


class FinishIn(BaseModel):
    at: datetime | None = None
    odometer_km: OdometerKm | None = None
    delivered: int | None = Field(default=None, ge=0, le=10_000)
    failed: int | None = Field(default=None, ge=0, le=10_000)

    _utc = field_validator("at")(classmethod(lambda cls, v: to_utc(v)))


def _f(x) -> float | None:
    return float(x) if x is not None else None


def _out(t: Trip, reg: str | None, driver: str | None) -> dict:
    start, end = _f(t.start_odometer_km), _f(t.end_odometer_km)
    return {"id": str(t.id), "vehicle_id": str(t.vehicle_id), "registration": reg,
            "driver_id": str(t.driver_id) if t.driver_id else None, "driver_name": driver,
            "reference": t.reference, "origin": t.origin, "destination": t.destination, "status": t.status,
            **{k: _iso(getattr(t, k)) for k in _TIMES},
            "planned_distance_km": _f(t.planned_distance_km), "start_odometer_km": start, "end_odometer_km": end,
            "distance_km": round(end - start, 1) if start is not None and end is not None else None,
            "stops": t.stops, "delivered": t.delivered, "failed": t.failed, "notes": t.notes}


def _respond(db: Session, t: Trip) -> dict:
    v = db.get(Vehicle, t.vehicle_id)
    d = db.get(Driver, t.driver_id) if t.driver_id else None
    return _out(t, v.registration if v else None, d.full_name if d else None)


def _check_refs(db: Session, p: Principal, vehicle_id: uuid.UUID | None, driver_id: uuid.UUID | None) -> None:
    if vehicle_id:
        _owned(db, Vehicle, vehicle_id, p, "Vehicle")
    if driver_id:
        _owned(db, Driver, driver_id, p, "Driver")


def _u(dt: datetime | None) -> datetime | None:
    """Compare stored (possibly zone-less, from SQLite) and incoming times on the same footing."""
    return to_utc(dt)


def _settle(db: Session, t: Trip) -> None:
    """Fill in what a status implies and reject combinations that can't be true."""
    now = _now()
    if t.status == "completed" and t.actual_arrival is None:
        t.actual_arrival = now
    if t.status == "in_progress" and t.actual_departure is None:
        t.actual_departure = now
    if t.status == "completed" and t.actual_departure is None:
        # nobody recorded leaving: take the planned time, unless the trip ran early and was already over by then
        t.actual_departure = min(_u(t.planned_departure), _u(t.actual_arrival))
    if t.status == "scheduled":
        t.actual_departure = t.actual_arrival = None
    if t.status == "in_progress":
        t.actual_arrival = None

    if _u(t.planned_arrival) <= _u(t.planned_departure):
        raise HTTPException(422, "Planned arrival must be after planned departure")
    if t.actual_arrival and t.actual_departure and _u(t.actual_arrival) < _u(t.actual_departure):
        # forms give times to the minute, while Start records the second: same minute counts as equal
        if _u(t.actual_arrival) < _u(t.actual_departure).replace(second=0, microsecond=0):
            raise HTTPException(422, "Arrival can't be before departure")
        t.actual_arrival = t.actual_departure
    for when in (t.actual_departure, t.actual_arrival):
        if when and _u(when) > now + timedelta(minutes=5):
            raise HTTPException(422, "Actual times can't be in the future")
    if t.start_odometer_km is not None and t.end_odometer_km is not None and float(t.end_odometer_km) < float(t.start_odometer_km):
        raise HTTPException(422, "End odometer can't be below the start reading")
    if (t.delivered or 0) + (t.failed or 0) > t.stops and t.stops:
        raise HTTPException(422, "Delivered and failed drops can't add up to more than the planned stops")

    if t.status == "in_progress":
        clash = db.scalar(select(Trip.id).where(Trip.vehicle_id == t.vehicle_id, Trip.status == "in_progress",
                                                Trip.id != t.id))
        if clash:
            raise HTTPException(409, "This vehicle is already on another trip. Finish that one first.")
    if t.status == "completed":
        _bump_odometer(db.get(Vehicle, t.vehicle_id), _f(t.end_odometer_km))


@router.get("/trips")
def list_trips(start: datetime | None = None, end: datetime | None = None, vehicle_id: uuid.UUID | None = None,
               driver_id: uuid.UUID | None = None, status: TripStatus | None = None,
               limit: int = Query(500, ge=1, le=2000), p: Principal = Depends(tenant()),
               db: Session = Depends(get_db)):
    """Trips by planned departure, newest first. start/end bound the planned departure."""
    q = (select(Trip, Vehicle.registration, Driver.full_name)
         .join(Vehicle, Vehicle.id == Trip.vehicle_id)
         .outerjoin(Driver, Driver.id == Trip.driver_id)
         .where(Trip.organization_id == p.org_id))
    if start:
        q = q.where(Trip.planned_departure >= to_utc(start))
    if end:
        q = q.where(Trip.planned_departure < to_utc(end))
    if vehicle_id:
        q = q.where(Trip.vehicle_id == vehicle_id)
    if driver_id:
        q = q.where(Trip.driver_id == driver_id)
    if status:
        q = q.where(Trip.status == status)
    rows = db.execute(q.order_by(Trip.planned_departure.desc()).limit(limit)).all()
    return [_out(t, reg, name) for t, reg, name in rows]


@router.post("/trips", status_code=201)
def add_trip(body: TripIn, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    _check_refs(db, p, body.vehicle_id, body.driver_id)
    t = Trip(organization_id=p.org_id, created_by=p.user_id, **body.model_dump())
    t.reference = (t.reference or "").strip() or None
    db.add(t)
    db.flush()
    _settle(db, t)
    audit(db, p, "trip_create", "trip", str(t.id))
    db.commit()
    return _respond(db, t)


@router.patch("/trips/{trip_id}")
def update_trip(trip_id: uuid.UUID, body: TripPatch, p: Principal = Depends(tenant(EDITOR)),
                db: Session = Depends(get_db)):
    t = _owned(db, Trip, trip_id, p, "Trip")
    changes = body.model_dump(exclude_unset=True)
    _require(changes, "vehicle_id", "origin", "destination", "status", "planned_departure", "planned_arrival", "stops")
    # forms send every field: a vehicle or driver removed since stays on the trip, but can't be newly put on one
    _check_refs(db, p, *(changes[k] if k in changes and changes[k] != getattr(t, k) else None
                         for k in ("vehicle_id", "driver_id")))
    for k, val in changes.items():
        setattr(t, k, val)
    _settle(db, t)
    audit(db, p, "trip_update", "trip", str(t.id), {"fields": sorted(changes)})
    db.commit()
    return _respond(db, t)


@router.post("/trips/{trip_id}/start")
def start_trip(trip_id: uuid.UUID, body: StartIn, p: Principal = Depends(tenant(EDITOR)),
               db: Session = Depends(get_db)):
    t = _owned(db, Trip, trip_id, p, "Trip")
    if t.status != "scheduled":
        raise HTTPException(409, "Only a scheduled trip can be started")
    v = db.get(Vehicle, t.vehicle_id)
    t.status = "in_progress"
    t.actual_departure = body.at or _now()
    t.start_odometer_km = body.odometer_km if body.odometer_km is not None else v.odometer_km
    _settle(db, t)
    audit(db, p, "trip_start", "trip", str(t.id))
    db.commit()
    return _respond(db, t)


@router.post("/trips/{trip_id}/finish")
def finish_trip(trip_id: uuid.UUID, body: FinishIn, p: Principal = Depends(tenant(EDITOR)),
                db: Session = Depends(get_db)):
    t = _owned(db, Trip, trip_id, p, "Trip")
    if t.status not in ("scheduled", "in_progress"):
        raise HTTPException(409, "This trip is already finished or cancelled")
    t.status = "completed"
    t.actual_arrival = body.at or _now()
    if body.odometer_km is not None:
        t.end_odometer_km = body.odometer_km
    if body.delivered is not None:
        t.delivered = body.delivered
    if body.failed is not None:
        t.failed = body.failed
    _settle(db, t)
    audit(db, p, "trip_finish", "trip", str(t.id))
    db.commit()
    return _respond(db, t)


@router.post("/trips/{trip_id}/cancel")
def cancel_trip(trip_id: uuid.UUID, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    t = _owned(db, Trip, trip_id, p, "Trip")
    if t.status not in ("scheduled", "in_progress"):
        raise HTTPException(409, "This trip is already finished or cancelled")
    t.status = "cancelled"
    audit(db, p, "trip_cancel", "trip", str(t.id))
    db.commit()
    return _respond(db, t)


@router.delete("/trips/{trip_id}", status_code=204)
def delete_trip(trip_id: uuid.UUID, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    t = _owned(db, Trip, trip_id, p, "Trip")
    audit(db, p, "trip_delete", "trip", str(t.id), {"vehicle_id": str(t.vehicle_id), "status": t.status})
    db.delete(t)
    db.commit()
