"""Alerts for the signed-in client: list, count of open ones, and mark seen. Everyone in the client can use these."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, tenant
from app.db import get_db
from app.models import Alert, Vehicle, Zone

router = APIRouter(tags=["alerts"])


def _out(a: Alert, registration: str | None, zone_name: str | None = None) -> dict:
    # SQLite hands back times without a zone; they are UTC, and the browser must be told so
    iso = lambda t: (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).isoformat() if t else None  # noqa: E731
    return {"id": str(a.id), "vehicle_id": str(a.vehicle_id) if a.vehicle_id else None, "registration": registration,
            "kind": a.kind, "severity": a.severity, "description": a.description, "status": a.status,
            "top_speed_kmh": a.top_speed_kmh, "limit_kmh": a.limit_kmh, "lat": a.lat, "lon": a.lon,
            "email_status": a.email_status, "zone_name": zone_name, "place": a.place, "started_at": iso(a.started_at), "created_at": iso(a.created_at)}


@router.get("/alerts")
def list_alerts(status: Literal["open", "all"] = "open", limit: int = Query(50, ge=1, le=200),
                p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    q = (select(Alert, Vehicle.registration, Zone.name).outerjoin(Vehicle, Vehicle.id == Alert.vehicle_id)
         .outerjoin(Zone, Zone.id == Alert.zone_id)
         .where(Alert.organization_id == p.org_id).order_by(Alert.created_at.desc()).limit(limit))
    if status == "open":
        q = q.where(Alert.status == "open")
    return [_out(a, reg, zone) for a, reg, zone in db.execute(q).all()]


@router.get("/alerts/count")
def count_alerts(p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    n = db.scalar(select(func.count()).select_from(Alert).where(Alert.organization_id == p.org_id, Alert.status == "open"))
    return {"open": n or 0}


class SeenAll(BaseModel):
    through: datetime  # when the newest alert on the person's screen was created


@router.post("/alerts/seen")
def mark_all_seen(body: SeenAll, p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    """Marks every open alert up to `through`. One that came in after it hasn't been seen yet, so it stays open."""
    through = body.through.astimezone(timezone.utc) if body.through.tzinfo else body.through.replace(tzinfo=timezone.utc)
    n = db.execute(update(Alert).where(Alert.organization_id == p.org_id, Alert.status == "open", Alert.created_at <= through)
                   .values(status="acknowledged").execution_options(synchronize_session=False)).rowcount
    if n:
        audit(db, p, "alerts_seen_all", "alert", detail={"count": n})
    db.commit()
    return {"seen": n}


@router.post("/alerts/{alert_id}/seen", status_code=204)
def mark_seen(alert_id: uuid.UUID, p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    a = db.get(Alert, alert_id)
    if a is None or a.organization_id != p.org_id:
        raise HTTPException(404, "Alert not found")
    if a.status == "open":
        a.status = "acknowledged"
        audit(db, p, "alert_seen", "alert", str(a.id))
        db.commit()
    return Response(status_code=204)
