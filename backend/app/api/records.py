"""Records the admin team types in: drivers, driver-to-vehicle assignments, vehicle edits, fuel log,
maintenance log and other expenses. Every route scopes by principal.org_id, and ids that belong to
another organization return 404 (never 403), so other tenants' records can't be probed."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, tenant
from app.core.text import Litres, Money, OdometerKm, PricePerLitre, Registration, required_text
from app.db import get_db
from app.models import (Driver, DriverAssignment, Expense, FuelTransaction, MaintenanceRecord, Role, Vehicle,
                        VehicleZone, TownWatch, ZoneWatch)

router = APIRouter()

# Fleet managers and company admins enter day-to-day records; viewers read only.
EDITOR = Role.fleet_manager


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    """Timestamps are stored in UTC. SQLite hands them back without a zone, so mark them UTC explicitly;
    otherwise browsers read them as local time."""
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def to_utc(dt: datetime | None) -> datetime | None:
    """Store every timestamp in UTC (a time without a zone is taken as UTC)."""
    if dt is None:
        return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _owned(db: Session, model, obj_id: uuid.UUID, p: Principal, label: str, *, active_only: bool = True):
    q = select(model).where(model.id == obj_id, model.organization_id == p.org_id)
    if active_only and hasattr(model, "deleted_at"):
        q = q.where(model.deleted_at.is_(None))
    obj = db.scalar(q)
    if obj is None:
        raise HTTPException(404, f"{label} not found")
    return obj


def _bump_odometer(v: Vehicle, km: float | None) -> None:
    """A reading from a receipt or job card moves the vehicle's odometer forward, never back."""
    if km is not None and (v.odometer_km is None or km > float(v.odometer_km)):
        v.odometer_km = km


def _require(changes: dict, *fields: str) -> None:
    """PATCH bodies may leave a field out, but may not blank one the record can't do without."""
    for f in fields:
        if f in changes and changes[f] in (None, ""):
            raise HTTPException(422, f"{f.replace('_', ' ').capitalize()} is required")


def close_assignment(db: Session, vehicle: Vehicle, when: datetime | None = None) -> None:
    """End the vehicle's open assignment (if any) and clear its current driver."""
    for a in db.scalars(select(DriverAssignment).where(DriverAssignment.vehicle_id == vehicle.id,
                                                       DriverAssignment.ended_at.is_(None))):
        a.ended_at = when or _now()
    vehicle.assigned_driver_id = None


REGISTRATION_TAKEN = "Another vehicle already has this registration"


def _same_registration(db: Session, org_id: uuid.UUID, registration: str, but: uuid.UUID | None = None) -> Vehicle | None:
    """The client's vehicle with this registration in any mix of capitals: one in use first, else a removed one."""
    q = select(Vehicle).where(Vehicle.organization_id == org_id, func.lower(Vehicle.registration) == registration.lower())
    if but is not None:
        q = q.where(Vehicle.id != but)
    return db.scalars(q.order_by(Vehicle.deleted_at.is_not(None), Vehicle.deleted_at.desc())).first()


def add_vehicle(db: Session, org_id: uuid.UUID, data: dict) -> tuple[Vehicle, bool]:
    """A new vehicle, or the client's removed vehicle with the same registration brought back with its records.
    Returns the vehicle and whether it was brought back. Details left empty keep what was on file."""
    v = _same_registration(db, org_id, data["registration"])
    if v is not None and v.deleted_at is None:
        raise HTTPException(409, REGISTRATION_TAKEN)
    restored = v is not None
    if v is None:
        v = Vehicle(organization_id=org_id, **data)
        db.add(v)
    else:
        for k, val in data.items():
            if val is not None:
                setattr(v, k, val)
        v.deleted_at, v.status = None, "active"
        # alerts are set up afresh, so nobody from last time gets emails or texts
        v.speed_limit_kmh, v.alert_emails, v.sms_number, v.tracker_sms_status, v.tracker_sms_at = None, [], None, None, None
        for link in (VehicleZone, ZoneWatch, TownWatch):
            db.execute(delete(link).where(link.vehicle_id == v.id))
    try:
        db.flush()
    except IntegrityError:  # added by someone else at the same moment
        db.rollback()
        raise HTTPException(409, REGISTRATION_TAKEN)
    return v, restored


# ---------- drivers ----------
class DriverIn(BaseModel):
    full_name: required_text(160)
    phone: str | None = Field(default=None, max_length=40)
    email: EmailStr | None = None
    licence_number: str | None = Field(default=None, max_length=60)
    licence_expiry: date | None = None
    employment_status: Literal["active", "on_leave", "suspended"] = "active"


class DriverPatch(BaseModel):
    full_name: required_text(160) | None = None
    phone: str | None = Field(default=None, max_length=40)
    email: EmailStr | None = None
    licence_number: str | None = Field(default=None, max_length=60)
    licence_expiry: date | None = None
    employment_status: Literal["active", "on_leave", "suspended"] | None = None


class DriverOut(BaseModel):
    id: uuid.UUID
    full_name: str
    phone: str | None
    email: str | None
    licence_number: str | None
    licence_expiry: date | None
    employment_status: str
    vehicle_id: uuid.UUID | None = None
    vehicle_registration: str | None = None


def _driver_out(d: Driver, vehicle: Vehicle | None) -> DriverOut:
    return DriverOut(id=d.id, full_name=d.full_name, phone=d.phone, email=d.email, licence_number=d.licence_number,
                     licence_expiry=d.licence_expiry, employment_status=d.employment_status,
                     vehicle_id=vehicle.id if vehicle else None,
                     vehicle_registration=vehicle.registration if vehicle else None)


def _vehicle_by_driver(db: Session, p: Principal) -> dict[uuid.UUID, Vehicle]:
    rows = db.scalars(select(Vehicle).where(Vehicle.organization_id == p.org_id, Vehicle.deleted_at.is_(None),
                                            Vehicle.assigned_driver_id.is_not(None)))
    return {v.assigned_driver_id: v for v in rows}


@router.get("/drivers", response_model=list[DriverOut], tags=["drivers"])
def list_drivers(p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    drivers = db.scalars(select(Driver).where(Driver.organization_id == p.org_id, Driver.deleted_at.is_(None))
                         .order_by(Driver.full_name)).all()
    by_driver = _vehicle_by_driver(db, p)
    return [_driver_out(d, by_driver.get(d.id)) for d in drivers]


@router.post("/drivers", response_model=DriverOut, status_code=201, tags=["drivers"])
def create_driver(body: DriverIn, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    d = Driver(organization_id=p.org_id, **body.model_dump())
    db.add(d)
    db.flush()
    audit(db, p, "driver_create", "driver", str(d.id))
    db.commit()
    return _driver_out(d, None)


@router.patch("/drivers/{driver_id}", response_model=DriverOut, tags=["drivers"])
def update_driver(driver_id: uuid.UUID, body: DriverPatch, p: Principal = Depends(tenant(EDITOR)),
                  db: Session = Depends(get_db)):
    d = _owned(db, Driver, driver_id, p, "Driver")
    changes = body.model_dump(exclude_unset=True)
    _require(changes, "full_name", "employment_status")
    for k, val in changes.items():
        setattr(d, k, val)
    if d.employment_status != "active":  # drivers on leave or suspended hand their vehicle back
        for v in db.scalars(select(Vehicle).where(Vehicle.organization_id == p.org_id, Vehicle.assigned_driver_id == d.id)):
            close_assignment(db, v)
    audit(db, p, "driver_update", "driver", str(d.id), {"fields": sorted(changes)})
    db.commit()
    return _driver_out(d, _vehicle_by_driver(db, p).get(d.id))


@router.delete("/drivers/{driver_id}", status_code=204, tags=["drivers"])
def remove_driver(driver_id: uuid.UUID, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    """Soft delete: past fuel and assignment records keep pointing at the driver."""
    d = _owned(db, Driver, driver_id, p, "Driver")
    for v in db.scalars(select(Vehicle).where(Vehicle.organization_id == p.org_id, Vehicle.assigned_driver_id == d.id)):
        close_assignment(db, v)
    d.deleted_at, d.employment_status = _now(), "left"
    audit(db, p, "driver_remove", "driver", str(d.id))
    db.commit()


# ---------- vehicles: edit + driver assignment ----------
class VehiclePatch(BaseModel):
    registration: Registration | None = None
    name: str | None = Field(default=None, max_length=120)
    make: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=60)
    year: int | None = Field(default=None, ge=1950, le=2100)
    category: str | None = Field(default=None, max_length=40)
    vin: str | None = Field(default=None, max_length=32)
    fuel_type: str | None = Field(default=None, max_length=20)
    tank_capacity_l: float | None = Field(default=None, gt=0, le=100_000)
    baseline_l_per_100km: float | None = Field(default=None, gt=0, le=1000)
    traccar_device_id: int | None = None
    odometer_km: OdometerKm | None = None
    group_name: str | None = Field(default=None, max_length=80)
    insurance_expiry: date | None = None
    licence_expiry: date | None = None
    status: Literal["active", "in_workshop", "out_of_service"] | None = None


@router.patch("/vehicles/{vehicle_id}", tags=["vehicles"])
def update_vehicle(vehicle_id: uuid.UUID, body: VehiclePatch, p: Principal = Depends(tenant(EDITOR)),
                   db: Session = Depends(get_db)):
    from app.api.routes import VehicleOut  # shared response shape
    v = _owned(db, Vehicle, vehicle_id, p, "Vehicle")
    changes = body.model_dump(exclude_unset=True)
    _require(changes, "registration", "status")
    if changes.get("registration", v.registration) != v.registration:
        clash = _same_registration(db, p.org_id, changes["registration"], but=v.id)
        if clash is not None and clash.deleted_at is None:
            raise HTTPException(409, REGISTRATION_TAKEN)
        if clash is not None:
            raise HTTPException(409, "A removed vehicle has this registration. Use Add vehicle with it to bring that "
                                     "vehicle back with its records.")
    if "traccar_device_id" in changes:
        # tracker ids are small sequential numbers: only Intrafleet admins link them (Admin > Trackers)
        from app.api.routes import NO_TRACKER_LINKING
        raise HTTPException(403, NO_TRACKER_LINKING)
    for k, val in changes.items():
        setattr(v, k, val)
    audit(db, p, "vehicle_update", "vehicle", str(v.id), {"fields": sorted(changes)})
    db.commit()
    return VehicleOut.model_validate(v)


class SpeedAlertIn(BaseModel):
    speed_limit_kmh: float | None = Field(default=None, ge=10, le=250)  # None = no alerts
    alert_emails: list[EmailStr] = Field(default_factory=list, max_length=10)
    sms_number: str | None = None  # blank = no text alerts

    @field_validator("sms_number")
    @classmethod
    def _phone(cls, v):
        from app.alerts.tracker_sms import normalise_phone
        return normalise_phone(v) if v and v.strip() else None


@router.put("/vehicles/{vehicle_id}/speed-alert", tags=["vehicles"])
def set_speed_alert(vehicle_id: uuid.UUID, body: SpeedAlertIn, p: Principal = Depends(tenant(Role.company_admin)),
                    db: Session = Depends(get_db)):
    """Speed limit and who gets the email, for one vehicle. Company admins only."""
    from app.api.routes import VehicleOut
    v = _owned(db, Vehicle, vehicle_id, p, "Vehicle")
    if v.speed_limit_kmh is None and body.speed_limit_kmh is not None:
        # alerts back on: start from now, never from driving that happened while they were off
        from app.models import SpeedWatch
        watch = db.get(SpeedWatch, v.id)
        if watch is not None:
            db.delete(watch)
    v.speed_limit_kmh = body.speed_limit_kmh
    v.alert_emails = list(dict.fromkeys(str(e).lower() for e in body.alert_emails))  # lower-case, no repeats
    if "sms_number" in body.model_fields_set:
        v.sms_number = body.sms_number
    audit(db, p, "vehicle_speed_alert", "vehicle", str(v.id),
          {"speed_limit_kmh": v.speed_limit_kmh, "recipients": len(v.alert_emails)})
    db.commit()
    return VehicleOut.model_validate(v)


class AssignIn(BaseModel):
    driver_id: uuid.UUID | None  # null = unassign
    notes: str | None = Field(default=None, max_length=500)


@router.put("/vehicles/{vehicle_id}/driver", tags=["vehicles"])
def assign_driver(vehicle_id: uuid.UUID, body: AssignIn, p: Principal = Depends(tenant(EDITOR)),
                  db: Session = Depends(get_db)):
    """Give a vehicle to a driver (or take it back). A driver holds one vehicle at a time, so assigning
    a driver who already has another vehicle moves them, and the change is kept in the history."""
    v = _owned(db, Vehicle, vehicle_id, p, "Vehicle")
    now = _now()
    if body.driver_id is None:
        close_assignment(db, v, now)
        audit(db, p, "driver_unassign", "vehicle", str(v.id))
        db.commit()
        return {"vehicle_id": str(v.id), "driver_id": None, "moved_from": None}
    d = _owned(db, Driver, body.driver_id, p, "Driver")
    if d.employment_status != "active":
        raise HTTPException(409, "Only active drivers can be assigned a vehicle")
    if v.assigned_driver_id == d.id:
        return {"vehicle_id": str(v.id), "driver_id": str(d.id), "moved_from": None}
    moved_from = None
    for other in db.scalars(select(Vehicle).where(Vehicle.organization_id == p.org_id, Vehicle.assigned_driver_id == d.id)):
        close_assignment(db, other, now)
        moved_from = other.registration
    close_assignment(db, v, now)
    v.assigned_driver_id = d.id
    db.add(DriverAssignment(organization_id=p.org_id, vehicle_id=v.id, driver_id=d.id, started_at=now,
                            assigned_by=p.user_id, notes=body.notes))
    audit(db, p, "driver_assign", "vehicle", str(v.id), {"driver_id": str(d.id)})
    db.commit()
    return {"vehicle_id": str(v.id), "driver_id": str(d.id), "moved_from": moved_from}


@router.get("/assignments", tags=["vehicles"])
def assignment_history(vehicle_id: uuid.UUID | None = None, driver_id: uuid.UUID | None = None,
                       limit: int = Query(100, ge=1, le=500), p: Principal = Depends(tenant()),
                       db: Session = Depends(get_db)):
    q = (select(DriverAssignment, Vehicle.registration, Driver.full_name)
         .join(Vehicle, Vehicle.id == DriverAssignment.vehicle_id)
         .join(Driver, Driver.id == DriverAssignment.driver_id)
         .where(DriverAssignment.organization_id == p.org_id))
    if vehicle_id:
        q = q.where(DriverAssignment.vehicle_id == vehicle_id)
    if driver_id:
        q = q.where(DriverAssignment.driver_id == driver_id)
    rows = db.execute(q.order_by(DriverAssignment.started_at.desc()).limit(limit)).all()
    return [{"id": str(a.id), "vehicle_id": str(a.vehicle_id), "registration": reg, "driver_id": str(a.driver_id),
             "driver_name": name, "started_at": _iso(a.started_at),
             "ended_at": _iso(a.ended_at), "notes": a.notes} for a, reg, name in rows]


# ---------- fuel log ----------
class FuelPatch(BaseModel):
    vehicle_id: uuid.UUID | None = None
    driver_id: uuid.UUID | None = None
    occurred_at: datetime | None = None
    litres: Litres | None = None
    price_per_litre: PricePerLitre | None = None
    total_cost: Money | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    station: str | None = Field(default=None, max_length=120)
    odometer_km: OdometerKm | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("occurred_at")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return to_utc(v)


def _fuel_out(t: FuelTransaction, reg: str | None, driver: str | None) -> dict:
    f = lambda x: float(x) if x is not None else None  # noqa: E731
    return {"id": str(t.id), "vehicle_id": str(t.vehicle_id), "registration": reg,
            "driver_id": str(t.driver_id) if t.driver_id else None, "driver_name": driver,
            "occurred_at": _iso(t.occurred_at), "litres": f(t.litres), "price_per_litre": f(t.price_per_litre),
            "total_cost": f(t.total_cost), "currency": t.currency, "station": t.station,
            "odometer_km": f(t.odometer_km), "notes": t.notes, "source": t.source.value}


def check_fuel_refs(db: Session, p: Principal, vehicle_id: uuid.UUID | None, driver_id: uuid.UUID | None) -> Vehicle | None:
    """Vehicle and driver on a fuel record must both belong to the caller's organization."""
    v = _owned(db, Vehicle, vehicle_id, p, "Vehicle", active_only=False) if vehicle_id else None
    if driver_id:
        _owned(db, Driver, driver_id, p, "Driver", active_only=False)
    return v


@router.get("/fuel", tags=["fuel"])
def list_fuel(vehicle_id: uuid.UUID | None = None, start: datetime | None = None, end: datetime | None = None,
              limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
              p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    q = (select(FuelTransaction, Vehicle.registration, Driver.full_name)
         .join(Vehicle, Vehicle.id == FuelTransaction.vehicle_id)
         .outerjoin(Driver, Driver.id == FuelTransaction.driver_id)
         .where(FuelTransaction.organization_id == p.org_id))
    if vehicle_id:
        q = q.where(FuelTransaction.vehicle_id == vehicle_id)
    if start:
        q = q.where(FuelTransaction.occurred_at >= start)
    if end:
        q = q.where(FuelTransaction.occurred_at < end)
    rows = db.execute(q.order_by(FuelTransaction.occurred_at.desc(), FuelTransaction.id).limit(limit).offset(offset)).all()
    return [_fuel_out(t, reg, name) for t, reg, name in rows]


@router.patch("/fuel/{fuel_id}", tags=["fuel"])
def update_fuel(fuel_id: uuid.UUID, body: FuelPatch, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    t = _owned(db, FuelTransaction, fuel_id, p, "Fuel record")
    changes = body.model_dump(exclude_unset=True)
    _require(changes, "vehicle_id", "occurred_at", "litres", "currency")
    v = check_fuel_refs(db, p, changes.get("vehicle_id"), changes.get("driver_id"))
    if "currency" in changes and changes["currency"]:
        changes["currency"] = changes["currency"].upper()
    for k, val in changes.items():
        setattr(t, k, val)
    # keep the cost consistent when only litres or price changed
    if "total_cost" not in changes and ({"litres", "price_per_litre"} & changes.keys()) and t.price_per_litre is not None:
        t.total_cost = round(float(t.litres) * float(t.price_per_litre), 2)
    _bump_odometer(v or db.get(Vehicle, t.vehicle_id), changes.get("odometer_km"))
    audit(db, p, "fuel_update", "fuel_transaction", str(t.id), {"fields": sorted(changes)})
    db.commit()
    return _fuel_out(t, db.get(Vehicle, t.vehicle_id).registration,
                     db.get(Driver, t.driver_id).full_name if t.driver_id else None)


@router.delete("/fuel/{fuel_id}", status_code=204, tags=["fuel"])
def delete_fuel(fuel_id: uuid.UUID, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    t = _owned(db, FuelTransaction, fuel_id, p, "Fuel record")
    # the audit entry keeps what was removed, so a mistaken delete can be re-entered
    audit(db, p, "fuel_delete", "fuel_transaction", str(t.id),
          {"vehicle_id": str(t.vehicle_id), "occurred_at": _iso(t.occurred_at), "litres": float(t.litres),
           "total_cost": float(t.total_cost) if t.total_cost is not None else None, "currency": t.currency})
    db.delete(t)
    db.commit()


# ---------- maintenance log ----------
MaintKind = Literal["service", "repair", "tyres", "inspection", "other"]
MaintStatus = Literal["scheduled", "in_workshop", "completed"]


class MaintenanceIn(BaseModel):
    vehicle_id: uuid.UUID
    kind: MaintKind
    status: MaintStatus = "completed"
    description: required_text(2000)
    performed_on: date
    odometer_km: OdometerKm | None = None
    cost: Money | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    workshop: str | None = Field(default=None, max_length=120)
    next_due_on: date | None = None
    next_due_km: OdometerKm | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _cost_needs_currency(self):
        if self.cost is not None and not self.currency:
            raise ValueError("currency is required when a cost is given")
        return self


class MaintenancePatch(BaseModel):
    kind: MaintKind | None = None
    status: MaintStatus | None = None
    description: required_text(2000) | None = None
    performed_on: date | None = None
    odometer_km: OdometerKm | None = None
    cost: Money | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    workshop: str | None = Field(default=None, max_length=120)
    next_due_on: date | None = None
    next_due_km: OdometerKm | None = None
    notes: str | None = Field(default=None, max_length=2000)


def _maint_out(m: MaintenanceRecord, reg: str | None) -> dict:
    f = lambda x: float(x) if x is not None else None  # noqa: E731
    return {"id": str(m.id), "vehicle_id": str(m.vehicle_id), "registration": reg, "kind": m.kind, "status": m.status,
            "description": m.description, "performed_on": m.performed_on.isoformat(), "odometer_km": f(m.odometer_km),
            "cost": f(m.cost), "currency": m.currency, "workshop": m.workshop,
            "next_due_on": m.next_due_on.isoformat() if m.next_due_on else None, "next_due_km": f(m.next_due_km),
            "notes": m.notes}


def _sync_workshop_status(db: Session, v: Vehicle) -> None:
    """A vehicle with an open workshop job shows as in the workshop; it goes back to active when none remain.
    Call this only when a workshop job was opened, closed or removed: a vehicle set to "in workshop" by hand
    stays that way when other jobs are logged."""
    open_job = db.scalar(select(MaintenanceRecord.id).where(MaintenanceRecord.vehicle_id == v.id,
                                                            MaintenanceRecord.status == "in_workshop"))
    if open_job and v.status == "active":
        v.status = "in_workshop"
    elif not open_job and v.status == "in_workshop":
        v.status = "active"


@router.get("/maintenance", tags=["maintenance"])
def list_maintenance(vehicle_id: uuid.UUID | None = None, status: MaintStatus | None = None,
                     limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0),
                     p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    q = (select(MaintenanceRecord, Vehicle.registration).join(Vehicle, Vehicle.id == MaintenanceRecord.vehicle_id)
         .where(MaintenanceRecord.organization_id == p.org_id))
    if vehicle_id:
        q = q.where(MaintenanceRecord.vehicle_id == vehicle_id)
    if status:
        q = q.where(MaintenanceRecord.status == status)
    rows = db.execute(q.order_by(MaintenanceRecord.performed_on.desc(), MaintenanceRecord.created_at.desc(), MaintenanceRecord.id)
                      .limit(limit).offset(offset)).all()
    return [_maint_out(m, reg) for m, reg in rows]


@router.post("/maintenance", status_code=201, tags=["maintenance"])
def add_maintenance(body: MaintenanceIn, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    v = _owned(db, Vehicle, body.vehicle_id, p, "Vehicle")
    data = body.model_dump()
    if data["currency"]:
        data["currency"] = data["currency"].upper()
    m = MaintenanceRecord(organization_id=p.org_id, **data)
    db.add(m)
    db.flush()
    if m.status == "completed":
        _bump_odometer(v, body.odometer_km)
    if m.status != "scheduled":  # planning a job says nothing about where the vehicle is now
        _sync_workshop_status(db, v)
    audit(db, p, "maintenance_create", "maintenance_record", str(m.id))
    db.commit()
    return _maint_out(m, v.registration)


@router.patch("/maintenance/{record_id}", tags=["maintenance"])
def update_maintenance(record_id: uuid.UUID, body: MaintenancePatch, p: Principal = Depends(tenant(EDITOR)),
                       db: Session = Depends(get_db)):
    m = _owned(db, MaintenanceRecord, record_id, p, "Maintenance record")
    changes = body.model_dump(exclude_unset=True)
    _require(changes, "kind", "status", "description", "performed_on")
    if changes.get("currency"):
        changes["currency"] = changes["currency"].upper()
    was = m.status
    for k, val in changes.items():
        setattr(m, k, val)
    if m.cost is not None and not m.currency:
        raise HTTPException(422, "Currency is required when a cost is given")
    v = db.get(Vehicle, m.vehicle_id)
    if m.status == "completed":
        _bump_odometer(v, float(m.odometer_km) if m.odometer_km is not None else None)
    db.flush()
    if m.status != was:
        _sync_workshop_status(db, v)
    audit(db, p, "maintenance_update", "maintenance_record", str(m.id), {"fields": sorted(changes)})
    db.commit()
    return _maint_out(m, v.registration)


@router.delete("/maintenance/{record_id}", status_code=204, tags=["maintenance"])
def delete_maintenance(record_id: uuid.UUID, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    m = _owned(db, MaintenanceRecord, record_id, p, "Maintenance record")
    v = db.get(Vehicle, m.vehicle_id)
    audit(db, p, "maintenance_delete", "maintenance_record", str(m.id),
          {"vehicle_id": str(m.vehicle_id), "kind": m.kind, "performed_on": m.performed_on.isoformat()})
    was = m.status
    db.delete(m)
    db.flush()
    if was == "in_workshop":
        _sync_workshop_status(db, v)
    db.commit()


# ---------- other expenses ----------
ExpenseCategory = Literal["tolls", "insurance", "licensing", "parking", "fines", "tyres", "cleaning", "other"]


class ExpenseIn(BaseModel):
    vehicle_id: uuid.UUID | None = None  # null = fleet-wide cost
    category: ExpenseCategory
    amount: float = Field(gt=0, le=9_999_999_999)
    currency: str = Field(min_length=3, max_length=3)
    incurred_on: date
    description: str | None = Field(default=None, max_length=2000)


class ExpensePatch(BaseModel):
    vehicle_id: uuid.UUID | None = None
    category: ExpenseCategory | None = None
    amount: float | None = Field(default=None, gt=0, le=9_999_999_999)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    incurred_on: date | None = None
    description: str | None = Field(default=None, max_length=2000)


def _expense_out(e: Expense, reg: str | None) -> dict:
    return {"id": str(e.id), "vehicle_id": str(e.vehicle_id) if e.vehicle_id else None, "registration": reg,
            "category": e.category, "amount": float(e.amount), "currency": e.currency,
            "incurred_on": e.incurred_on.isoformat(), "description": e.description}


@router.get("/expenses", tags=["expenses"])
def list_expenses(vehicle_id: uuid.UUID | None = None, start: date | None = None, end: date | None = None,
                  limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0),
                  p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    q = (select(Expense, Vehicle.registration).outerjoin(Vehicle, Vehicle.id == Expense.vehicle_id)
         .where(Expense.organization_id == p.org_id))
    if vehicle_id:
        q = q.where(Expense.vehicle_id == vehicle_id)
    if start:
        q = q.where(Expense.incurred_on >= start)
    if end:
        q = q.where(Expense.incurred_on < end)
    rows = db.execute(q.order_by(Expense.incurred_on.desc(), Expense.created_at.desc(), Expense.id).limit(limit).offset(offset)).all()
    return [_expense_out(e, reg) for e, reg in rows]


@router.post("/expenses", status_code=201, tags=["expenses"])
def add_expense(body: ExpenseIn, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    v = _owned(db, Vehicle, body.vehicle_id, p, "Vehicle") if body.vehicle_id else None
    data = body.model_dump()
    data["currency"] = data["currency"].upper()
    e = Expense(organization_id=p.org_id, **data)
    db.add(e)
    db.flush()
    audit(db, p, "expense_create", "expense", str(e.id))
    db.commit()
    return _expense_out(e, v.registration if v else None)


@router.patch("/expenses/{expense_id}", tags=["expenses"])
def update_expense(expense_id: uuid.UUID, body: ExpensePatch, p: Principal = Depends(tenant(EDITOR)),
                   db: Session = Depends(get_db)):
    e = _owned(db, Expense, expense_id, p, "Expense")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("vehicle_id"):
        _owned(db, Vehicle, changes["vehicle_id"], p, "Vehicle", active_only=False)
    _require(changes, "category", "amount", "currency", "incurred_on")
    if changes.get("currency"):
        changes["currency"] = changes["currency"].upper()
    for k, val in changes.items():
        setattr(e, k, val)
    audit(db, p, "expense_update", "expense", str(e.id), {"fields": sorted(changes)})
    db.commit()
    v = db.get(Vehicle, e.vehicle_id) if e.vehicle_id else None
    return _expense_out(e, v.registration if v else None)


@router.delete("/expenses/{expense_id}", status_code=204, tags=["expenses"])
def delete_expense(expense_id: uuid.UUID, p: Principal = Depends(tenant(EDITOR)), db: Session = Depends(get_db)):
    e = _owned(db, Expense, expense_id, p, "Expense")
    audit(db, p, "expense_delete", "expense", str(e.id),
          {"category": e.category, "amount": float(e.amount), "currency": e.currency, "incurred_on": e.incurred_on.isoformat()})
    db.delete(e)
    db.commit()
