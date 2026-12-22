"""Intrafleet admin routes: clients, trackers and other admins. Every route here needs platform_admin()."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, platform_admin
from app.api.team import INVITE_DAYS
from app.core.security import create_access_token, new_refresh_token
from app.core.text import slugify
from app.db import get_db
from app.models import Invitation, Membership, Organization, Role, Vehicle

router = APIRouter(prefix="/platform", tags=["platform"])


# ---------- viewing the app as a client ----------
class ViewIn(BaseModel):
    organization_id: uuid.UUID | None  # null = back to the Admin area


@router.post("/view")
def view_as(body: ViewIn, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    """A new access token for the chosen client. The refresh cookie stays as it is; the browser passes the
    client id again when it refreshes."""
    if body.organization_id is not None:
        org = db.get(Organization, body.organization_id)
        if org is None or org.deleted_at is not None:
            raise HTTPException(404, "Client not found")
    audit(db, Principal(p.user_id, body.organization_id, Role.super_admin, as_admin=body.organization_id is not None),
          "admin_view_client" if body.organization_id else "admin_view_platform")
    db.commit()
    return {"access_token": create_access_token(p.user_id, body.organization_id, Role.super_admin.value),
            "refresh_token": "", "token_type": "bearer"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ---------- clients ----------
@router.get("/clients")
def clients(p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    vehicles = dict(db.execute(select(Vehicle.organization_id, func.count()).where(Vehicle.deleted_at.is_(None))
                               .group_by(Vehicle.organization_id)).all())
    users = dict(db.execute(select(Membership.organization_id, func.count()).group_by(Membership.organization_id)).all())
    orgs = db.scalars(select(Organization).where(Organization.deleted_at.is_(None)).order_by(Organization.name)).all()
    return [{"id": str(o.id), "name": o.name, "slug": o.slug, "is_demo": o.is_demo, "vehicles": vehicles.get(o.id, 0),
             "users": users.get(o.id, 0), "created_at": _aware(o.created_at).isoformat()} for o in orgs]


class ClientIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    admin_email: EmailStr
    admin_name: str | None = Field(default=None, max_length=160)


def _free_slug(db: Session, name: str) -> str:
    base = slugify(name) or "client"
    taken = set(db.scalars(select(Organization.slug).where(Organization.slug.like(f"{base}%"))))
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base[:76]}-{n}", n + 1
    return slug


@router.post("/clients", status_code=201)
def create_client(body: ClientIn, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    """A new client account, plus a one-time invite link for its first user, who becomes the client's admin."""
    org = Organization(name=body.name.strip(), slug=_free_slug(db, body.name))
    db.add(org)
    db.flush()
    raw, hashed = new_refresh_token()
    inv = Invitation(organization_id=org.id, email=body.admin_email.lower(), role=Role.company_admin,
                     full_name=(body.admin_name or "").strip() or None, token_hash=hashed, invited_by=p.user_id,
                     expires_at=_now() + timedelta(days=INVITE_DAYS))
    db.add(inv)
    audit(db, p, "client_create", "organization", str(org.id))  # no email or token in the log
    db.commit()
    return {"id": str(org.id), "name": org.name, "slug": org.slug,
            "invite": {"token": raw, "expires_at": inv.expires_at.isoformat()}}
