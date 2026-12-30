"""Intrafleet admin routes: clients, trackers and other admins. Every route here needs platform_admin()."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, platform_admin
from app.api.engine import refuse_while_cut
from app.api.password_reset import send_link_from_admin
from app.api.records import REGISTRATION_TAKEN, add_vehicle
from app.api.team import INVITE_DAYS
from app.core import two_step
from app.core.security import create_access_token, new_refresh_token
from app.core.sessions import end_all_sessions
from app.core.text import Registration, required_text, slugify
from app.db import get_db
from app.invite_mail import send_invite
from app.models import Invitation, Membership, Organization, PlatformInvitation, Role, User, Vehicle
from app.traccar.client import TraccarClient, TraccarError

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
    name: required_text(160)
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
    out = {"id": str(org.id), "name": org.name, "slug": org.slug}
    mail = dict(email=inv.email, name=inv.full_name, organization=org.name, token=raw, expires_at=inv.expires_at)
    db.commit()  # before the email, so the link in it always works
    return {**out, "invite": {"token": raw, "expires_at": mail["expires_at"].isoformat(),
                              "email_status": send_invite(**mail)}}



@router.get("/clients/{org_id}/vehicles")
def client_vehicles(org_id: uuid.UUID, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    """A client's active vehicles, for picking one when assigning a tracker."""
    org = db.get(Organization, org_id)
    if org is None or org.deleted_at is not None:
        raise HTTPException(404, "Client not found")
    rows = db.scalars(select(Vehicle).where(Vehicle.organization_id == org_id, Vehicle.deleted_at.is_(None))
                      .order_by(Vehicle.registration))
    return [{"id": str(v.id), "registration": v.registration, "name": v.name,
             "traccar_device_id": v.traccar_device_id} for v in rows]


# ---------- trackers ----------
async def _devices() -> list[dict]:
    client = TraccarClient()
    try:
        return await client.devices()
    except TraccarError as e:
        raise HTTPException(502, str(e))
    finally:
        await client.aclose()


def _holders(db: Session) -> dict[int, tuple[Vehicle, Organization]]:
    """device id -> the active vehicle that has it, and its client."""
    rows = db.execute(select(Vehicle, Organization).join(Organization, Organization.id == Vehicle.organization_id)
                      .where(Vehicle.deleted_at.is_(None), Vehicle.traccar_device_id.is_not(None))).all()
    return {v.traccar_device_id: (v, o) for v, o in rows}


def _tracker_row(d: dict, held: tuple[Vehicle, Organization] | None) -> dict:
    v, o = held if held else (None, None)
    return {"device_id": d["id"], "imei": d.get("uniqueId"), "name": d.get("name"), "model": d.get("model"),
            "last_update": d.get("lastUpdate"), "status": d.get("status"),
            "client": {"id": str(o.id), "name": o.name} if o else None,
            "vehicle": {"id": str(v.id), "registration": v.registration} if v else None,
            "engine_cutoff": bool(v and v.engine_cutoff_fitted)}


@router.get("/trackers")
async def trackers(p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    held = _holders(db)
    return [_tracker_row(d, held.get(d["id"])) for d in await _devices()]


class TrackerIn(BaseModel):
    imei: str = Field(pattern=r"^\d{15}$")
    model: str | None = Field(default=None, max_length=60)
    name: str | None = Field(default=None, max_length=120)


@router.post("/trackers", status_code=201)
async def add_tracker(body: TrackerIn, response: Response, p: Principal = Depends(platform_admin),
                      db: Session = Depends(get_db)):
    """Register a tracker in Traccar by its IMEI. Returns the existing one (200) if Traccar already has it."""
    client = TraccarClient()
    try:
        d = await client.find_device(body.imei)
        if d is not None:
            response.status_code = 200
        else:
            d = await client.create_device(body.imei, (body.name or "").strip() or f"Tracker {body.imei[-6:]}",
                                           body.model)
            audit(db, p, "tracker_add", "device", str(d["id"]))
            db.commit()
    except TraccarError as e:
        raise HTTPException(502, str(e))
    finally:
        await client.aclose()
    return _tracker_row(d, _holders(db).get(d["id"]))


class AssignIn(BaseModel):
    organization_id: uuid.UUID
    vehicle_id: uuid.UUID | None = None  # put it on a vehicle the client already has...
    registration: Registration | None = None  # ...or create one
    name: str | None = Field(default=None, max_length=120)
    # the vehicle the admin saw the tracker on (null = unassigned); a mismatch means their list is out of date
    from_vehicle_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def one_target(self):
        if (self.vehicle_id is None) == (self.registration is None):
            raise ValueError("Give either vehicle_id or registration")
        return self


def _free(db: Session, device_id: int) -> Vehicle | None:
    """Take the tracker off whichever vehicle has it (the vehicle stays, with its records). Returns that vehicle."""
    old = db.scalar(select(Vehicle).where(Vehicle.traccar_device_id == device_id))
    if old is not None:
        refuse_while_cut(db, old)
        old.traccar_device_id, old.tracker_assigned_at, old.engine_cutoff_fitted = None, None, False
        db.flush()
    return old


@router.post("/trackers/{device_id}/assign")
async def assign_tracker(device_id: int, body: AssignIn, p: Principal = Depends(platform_admin),
                         db: Session = Depends(get_db)):
    device = next((d for d in await _devices() if d["id"] == device_id), None)
    if device is None:
        raise HTTPException(404, "Tracker not found")
    org = db.get(Organization, body.organization_id)
    if org is None or org.deleted_at is not None:
        raise HTTPException(404, "Client not found")
    if org.is_demo:
        raise HTTPException(409, "Demo accounts can't get real trackers")
    if body.vehicle_id is not None:
        target = db.scalar(select(Vehicle).where(Vehicle.id == body.vehicle_id, Vehicle.organization_id == org.id,
                                                 Vehicle.deleted_at.is_(None)))
        if target is None:
            raise HTTPException(404, "Vehicle not found")
        if target.traccar_device_id == device_id:
            return _tracker_row(device, (target, org))
        if target.traccar_device_id is not None:
            raise HTTPException(409, "This vehicle already has a tracker. Unassign it first.")
    else:
        try:
            target, _ = add_vehicle(db, org.id, {"registration": body.registration, "name": (body.name or "").strip() or None})
        except HTTPException as e:
            if e.detail != REGISTRATION_TAKEN:
                raise
            raise HTTPException(409, "This client already has a vehicle with that registration. Pick it instead.")
    if "from_vehicle_id" in body.model_fields_set:
        holder = db.scalar(select(Vehicle.id).where(Vehicle.traccar_device_id == device_id, Vehicle.deleted_at.is_(None)))
        if holder != body.from_vehicle_id:
            db.rollback()
            raise HTTPException(409, "This tracker was just assigned elsewhere. Reload and try again.")
    old = _free(db, device_id)
    target.traccar_device_id, target.tracker_assigned_at = device_id, _now()
    try:
        db.flush()
    except IntegrityError:  # someone else assigned it at the same moment
        db.rollback()
        raise HTTPException(409, "This tracker was just assigned elsewhere. Reload and try again.")
    audit(db, p, "tracker_assign", "device", str(device_id),
          {"organization_id": str(org.id), "vehicle_id": str(target.id),
           "from_vehicle_id": str(old.id) if old is not None else None})
    db.commit()
    return _tracker_row(device, (target, org))


@router.post("/trackers/{device_id}/unassign")
def unassign_tracker(device_id: int, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    old = _free(db, device_id)
    if old is not None:
        audit(db, p, "tracker_unassign", "device", str(device_id), {"vehicle_id": str(old.id)})
    db.commit()
    return {"device_id": device_id, "client": None, "vehicle": None}


class EngineCutoffIn(BaseModel):
    fitted: bool


@router.put("/trackers/{device_id}/engine-cutoff")
def set_engine_cutoff(device_id: int, body: EngineCutoffIn, p: Principal = Depends(platform_admin),
                      db: Session = Depends(get_db)):
    """Whether this tracker has a tested relay on the vehicle's engine. Only then can the client cut it off."""
    v = db.scalar(select(Vehicle).where(Vehicle.traccar_device_id == device_id, Vehicle.deleted_at.is_(None)))
    if v is None:
        raise HTTPException(409, "Assign this tracker to a vehicle first")
    if not body.fitted:
        refuse_while_cut(db, v)
    v.engine_cutoff_fitted = body.fitted
    audit(db, p, "engine_cutoff_fitted" if body.fitted else "engine_cutoff_removed", "vehicle", str(v.id),
          {"device_id": device_id})
    db.commit()
    return {"device_id": device_id, "engine_cutoff": v.engine_cutoff_fitted}


# ---------- Intrafleet admins ----------
def _admins(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.is_super_admin.is_(True), User.is_active.is_(True))
                           .order_by(User.full_name)))


def _live_admin_invites(db: Session, email: str | None = None):
    q = select(PlatformInvitation).where(PlatformInvitation.accepted_at.is_(None), PlatformInvitation.revoked_at.is_(None))
    if email is not None:
        q = q.where(PlatformInvitation.email == email)
    return db.scalars(q.order_by(PlatformInvitation.created_at.desc())).all()


@router.get("/admins")
def admins(p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    now = _now()
    return {"admins": [{"user_id": str(u.id), "email": u.email, "full_name": u.full_name, "is_you": u.id == p.user_id,
                        "two_step": u.mfa_secret is not None}
                       for u in _admins(db)],
            "invitations": [{"id": str(i.id), "email": i.email, "full_name": i.full_name,
                             "expires_at": _aware(i.expires_at).isoformat(), "expired": _aware(i.expires_at) < now}
                            for i in _live_admin_invites(db)]}


class AdminInviteIn(BaseModel):
    email: EmailStr
    full_name: str | None = Field(default=None, max_length=160)


@router.post("/admins/invitations", status_code=201)
def invite_admin(body: AdminInviteIn, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    email = body.email.lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is not None and user.is_super_admin:
        raise HTTPException(409, "This person is already an Intrafleet admin")
    if user is not None and db.scalar(select(Membership.id).where(Membership.user_id == user.id)):
        raise HTTPException(409, "This person already uses a client account. Invite them with a different email.")
    for old in _live_admin_invites(db, email):  # one live link per person
        old.revoked_at = _now()
    raw, hashed = new_refresh_token()
    inv = PlatformInvitation(email=email, full_name=(body.full_name or "").strip() or None, token_hash=hashed,
                             invited_by=p.user_id, expires_at=_now() + timedelta(days=INVITE_DAYS))
    db.add(inv)
    db.flush()
    audit(db, p, "admin_invite_create", "platform_invitation", str(inv.id))
    out = {"id": str(inv.id), "email": email, "expires_at": inv.expires_at.isoformat(), "token": raw}
    mail = dict(email=email, name=inv.full_name, organization="the Intrafleet admin team", token=raw,
                expires_at=inv.expires_at)
    db.commit()  # before the email, so the link in it always works
    return {**out, "email_status": send_invite(**mail)}


@router.delete("/admins/invitations/{invite_id}", status_code=204)
def revoke_admin_invite(invite_id: uuid.UUID, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    inv = db.get(PlatformInvitation, invite_id)
    if inv is None or inv.accepted_at or inv.revoked_at:
        raise HTTPException(404, "Invitation not found")
    inv.revoked_at = _now()
    audit(db, p, "admin_invite_revoke", "platform_invitation", str(inv.id))
    db.commit()


@router.delete("/admins/{user_id}", status_code=204)
def remove_admin(user_id: uuid.UUID, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    if user_id == p.user_id:
        raise HTTPException(409, "You can't remove yourself. Ask another admin.")
    user = db.get(User, user_id)
    if user is None or not user.is_super_admin:
        raise HTTPException(404, "Admin not found")
    if len(_admins(db)) <= 1:
        raise HTTPException(409, "There must always be at least one Intrafleet admin")
    user.is_super_admin = False
    two_step.forget(db, user)
    end_all_sessions(db, user.id)
    audit(db, p, "admin_remove", "user", str(user.id))
    db.commit()


@router.post("/admins/{user_id}/reset-two-step", status_code=204)
def reset_two_step(user_id: uuid.UUID, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    """For an admin who lost their phone: they set it up again at their next sign-in, which needs their password."""
    if user_id == p.user_id:
        raise HTTPException(409, "Use \"New phone\" for your own account")
    user = db.get(User, user_id)
    if user is None or not user.is_super_admin:
        raise HTTPException(404, "Admin not found")
    two_step.forget(db, user)
    end_all_sessions(db, user.id)
    audit(db, p, "two_step_reset", "user", str(user.id))
    db.commit()


@router.post("/admins/{user_id}/reset-password", status_code=201)
def reset_admin_password(user_id: uuid.UUID, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    """Email another admin a link to choose a new password. The link itself is never shown to whoever asks for it."""
    if user_id == p.user_id:
        raise HTTPException(409, "To change your own password, sign out and choose \"Forgot password?\"")
    user = db.get(User, user_id)
    if user is None or not user.is_super_admin or not user.is_active:
        raise HTTPException(404, "Admin not found")
    return send_link_from_admin(db, p, user, may_see_link=False)
