"""Client zones (circles) and which zones each vehicle must stay inside."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, tenant
from app.api.records import _owned
from app.db import get_db
from app.models import Role, Vehicle, VehicleZone, Zone, ZoneWatch

router = APIRouter()


class ZoneIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    center_lat: float = Field(ge=-90, le=90)
    center_lon: float = Field(ge=-180, le=180)
    radius_km: float = Field(gt=0, le=500)


class ZonePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    center_lat: float | None = Field(default=None, ge=-90, le=90)
    center_lon: float | None = Field(default=None, ge=-180, le=180)
    radius_km: float | None = Field(default=None, gt=0, le=500)


class VehicleZonesIn(BaseModel):
    zone_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)


def _out(db: Session, z: Zone) -> dict:
    count = db.scalar(select(func.count()).select_from(VehicleZone).where(VehicleZone.zone_id == z.id))
    return {"id": str(z.id), "name": z.name, "center_lat": z.center_lat, "center_lon": z.center_lon,
            "radius_km": z.radius_km, "vehicle_count": count}


@router.get("/zones", tags=["zones"])
def list_zones(p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    zones = db.scalars(select(Zone).where(Zone.organization_id == p.org_id, Zone.deleted_at.is_(None))
                       .order_by(Zone.name)).all()
    return [_out(db, z) for z in zones]


@router.post("/zones", status_code=201, tags=["zones"])
def create_zone(body: ZoneIn, p: Principal = Depends(tenant(Role.company_admin)), db: Session = Depends(get_db)):
    z = Zone(organization_id=p.org_id, **body.model_dump())
    z.name = z.name.strip()
    db.add(z)
    db.flush()
    audit(db, p, "zone_create", "zone", str(z.id), body.model_dump())
    db.commit()
    return _out(db, z)


@router.patch("/zones/{zone_id}", tags=["zones"])
def edit_zone(zone_id: uuid.UUID, body: ZonePatch, p: Principal = Depends(tenant(Role.company_admin)),
              db: Session = Depends(get_db)):
    z = _owned(db, Zone, zone_id, p, "Zone")
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for k, v in changes.items():
        setattr(z, k, v.strip() if isinstance(v, str) else v)
    if changes.keys() - {"name"}:
        # the circle moved: inside/outside must be worked out afresh, from now
        db.execute(delete(ZoneWatch).where(ZoneWatch.zone_id == z.id))
    audit(db, p, "zone_edit", "zone", str(z.id), changes)
    db.commit()
    return _out(db, z)


@router.delete("/zones/{zone_id}", status_code=204, tags=["zones"])
def delete_zone(zone_id: uuid.UUID, p: Principal = Depends(tenant(Role.company_admin)), db: Session = Depends(get_db)):
    z = _owned(db, Zone, zone_id, p, "Zone")
    z.deleted_at = datetime.now(timezone.utc)
    db.execute(delete(VehicleZone).where(VehicleZone.zone_id == z.id))
    db.execute(delete(ZoneWatch).where(ZoneWatch.zone_id == z.id))
    audit(db, p, "zone_delete", "zone", str(z.id))
    db.commit()


@router.put("/vehicles/{vehicle_id}/zones", tags=["zones"])
def set_vehicle_zones(vehicle_id: uuid.UUID, body: VehicleZonesIn, p: Principal = Depends(tenant(Role.company_admin)),
                      db: Session = Depends(get_db)):
    """The zones this vehicle must stay inside. Company admins only."""
    from app.api.routes import VehicleOut
    v = _owned(db, Vehicle, vehicle_id, p, "Vehicle")
    wanted = set(dict.fromkeys(body.zone_ids))
    for zid in wanted:
        _owned(db, Zone, zid, p, "Zone")  # 404 for another client's or a deleted zone
    current = set(db.scalars(select(VehicleZone.zone_id).where(VehicleZone.vehicle_id == v.id)))
    for zid in current - wanted:
        db.execute(delete(VehicleZone).where(VehicleZone.vehicle_id == v.id, VehicleZone.zone_id == zid))
        db.execute(delete(ZoneWatch).where(ZoneWatch.vehicle_id == v.id, ZoneWatch.zone_id == zid))
    for zid in wanted - current:
        db.add(VehicleZone(vehicle_id=v.id, zone_id=zid))
    audit(db, p, "vehicle_zones", "vehicle", str(v.id), {"zones": len(wanted)})
    db.commit()
    db.refresh(v)
    return VehicleOut.model_validate(v)
