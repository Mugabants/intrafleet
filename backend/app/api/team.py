"""Team management: company admins invite staff, change roles and remove people.

An invitation is a one-time link: it's emailed to the person, and returned so the admin can also pass it on
themselves. Only the token's hash is stored; a lost link is replaced by creating a new invitation."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, tenant
from app.core import password_reset
from app.core.security import (create_access_token, hash_password, hash_refresh, login_throttle, new_refresh_token,
                               verify_password)
from app.core.sessions import end_all_sessions, start_session
from app.db import get_db
from app.invite_mail import send_invite
from app.models import Invitation, Membership, Organization, PlatformInvitation, Role, User

router = APIRouter()

INVITE_DAYS = 7
MIN_PASSWORD = 10
TeamRole = Literal["company_admin", "fleet_manager", "viewer"]  # super admin is never granted from here
ADMIN = Role.company_admin


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    return None if dt is None else (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc))


def _user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


# ---------- members ----------
@router.get("/team", tags=["team"])
def team(p: Principal = Depends(tenant(ADMIN)), db: Session = Depends(get_db)):
    members = db.execute(select(Membership, User).join(User, User.id == Membership.user_id)
                         .where(Membership.organization_id == p.org_id).order_by(User.full_name)).all()
    invites = db.scalars(select(Invitation).where(Invitation.organization_id == p.org_id,
                                                  Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None))
                         .order_by(Invitation.created_at.desc())).all()
    now = _now()
    # an existing account only joins when its owner opens the link and enters their password
    emails = {i.email.lower() for i in invites}
    with_account = set(db.scalars(select(func.lower(User.email)).where(func.lower(User.email).in_(emails)))) if emails else set()
    return {
        "members": [{"user_id": str(u.id), "email": u.email, "full_name": u.full_name, "role": m.role.value,
                     "is_you": u.id == p.user_id, "active": u.is_active, "joined_at": _aware(m.created_at).isoformat()}
                    for m, u in members],
        "invitations": [{"id": str(i.id), "email": i.email, "full_name": i.full_name, "role": i.role.value,
                         "expires_at": _aware(i.expires_at).isoformat(), "expired": _aware(i.expires_at) < now,
                         "has_account": i.email.lower() in with_account}
                        for i in invites],
    }


class RoleIn(BaseModel):
    role: TeamRole


def _member(db: Session, p: Principal, user_id: uuid.UUID) -> Membership:
    m = db.scalar(select(Membership).where(Membership.organization_id == p.org_id, Membership.user_id == user_id))
    if m is None:
        raise HTTPException(404, "Member not found")
    return m


@router.patch("/team/members/{user_id}", tags=["team"])
def change_role(user_id: uuid.UUID, body: RoleIn, p: Principal = Depends(tenant(ADMIN)), db: Session = Depends(get_db)):
    if user_id == p.user_id:
        # admins can't demote themselves, so every organization keeps at least one admin
        raise HTTPException(409, "You can't change your own role. Ask another admin.")
    m = _member(db, p, user_id)
    old = m.role.value
    m.role = Role(body.role)
    audit(db, p, "member_role_change", "user", str(user_id), {"from": old, "to": body.role})
    db.commit()
    return {"user_id": str(user_id), "role": body.role}


@router.delete("/team/members/{user_id}", status_code=204, tags=["team"])
def remove_member(user_id: uuid.UUID, p: Principal = Depends(tenant(ADMIN)), db: Session = Depends(get_db)):
    """Removing someone takes effect on their next request: every request re-checks the membership."""
    if user_id == p.user_id:
        raise HTTPException(409, "You can't remove yourself. Ask another admin.")
    m = _member(db, p, user_id)
    db.delete(m)
    db.flush()
    # no organization left: end their sessions too
    if db.scalar(select(func.count()).select_from(Membership).where(Membership.user_id == user_id)) == 0:
        end_all_sessions(db, user_id)
    audit(db, p, "member_remove", "user", str(user_id))
    db.commit()


@router.post("/team/members/{user_id}/reset-password", status_code=201, tags=["team"])
def reset_member_password(user_id: uuid.UUID, p: Principal = Depends(tenant(ADMIN)), db: Session = Depends(get_db)):
    """Send someone a link to choose a new password. Their old one works until they use it."""
    from app.api.password_reset import send_link_from_admin  # it needs api.routes, which loads before this file

    if user_id == p.user_id:
        raise HTTPException(409, "To change your own password, sign out and choose \"Forgot password?\"")
    _member(db, p, user_id)
    user = db.get(User, user_id)
    if not user.is_active:
        raise HTTPException(409, "This account is switched off")
    elsewhere = db.scalar(select(Membership.id).where(Membership.user_id == user_id,
                                                      Membership.organization_id != p.org_id))
    return send_link_from_admin(db, p, user, not user.is_super_admin and (p.as_admin or elsewhere is None))


# ---------- invitations (admin side) ----------
class InviteIn(BaseModel):
    email: EmailStr
    full_name: str | None = Field(default=None, max_length=160)
    role: TeamRole = "fleet_manager"


@router.post("/team/invitations", status_code=201, tags=["team"])
def invite(body: InviteIn, p: Principal = Depends(tenant(ADMIN)), db: Session = Depends(get_db)):
    email = body.email.lower()
    existing = _user_by_email(db, email)
    if existing and db.scalar(select(Membership.id).where(Membership.organization_id == p.org_id,
                                                         Membership.user_id == existing.id)):
        raise HTTPException(409, "This person is already a member")
    # one live invitation per person: a new one replaces any earlier link
    for old in db.scalars(select(Invitation).where(Invitation.organization_id == p.org_id, Invitation.email == email,
                                                   Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None))):
        old.revoked_at = _now()
    raw, hashed = new_refresh_token()
    inv = Invitation(organization_id=p.org_id, email=email, full_name=(body.full_name or "").strip() or None,
                     role=Role(body.role), token_hash=hashed, invited_by=p.user_id,
                     expires_at=_now() + timedelta(days=INVITE_DAYS))
    db.add(inv)
    db.flush()
    audit(db, p, "invite_create", "invitation", str(inv.id), {"role": body.role})  # no email or token in the log
    org_name = db.get(Organization, p.org_id).name
    out = {"id": str(inv.id), "email": email, "role": body.role, "expires_at": inv.expires_at.isoformat(),
           "token": raw}  # shown once; the frontend turns it into /invite/<token>
    name, expires_at = inv.full_name, inv.expires_at
    db.commit()  # first, so an emailed link always works and no database connection waits for the mail server
    return {**out, "email_status": send_invite(email=email, name=name, organization=org_name, token=raw,
                                               expires_at=expires_at)}


@router.delete("/team/invitations/{invite_id}", status_code=204, tags=["team"])
def revoke_invite(invite_id: uuid.UUID, p: Principal = Depends(tenant(ADMIN)), db: Session = Depends(get_db)):
    inv = db.scalar(select(Invitation).where(Invitation.id == invite_id, Invitation.organization_id == p.org_id,
                                             Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None)))
    if inv is None:
        raise HTTPException(404, "Invitation not found")
    inv.revoked_at = _now()
    audit(db, p, "invite_revoke", "invitation", str(inv.id))
    db.commit()


# ---------- invitations (invitee side, no sign-in needed) ----------
PLATFORM_INVITE_ORG = "Intrafleet (admin)"


def _live_invite(db: Session, token: str) -> Invitation | PlatformInvitation:
    """A client invitation, or an invitation to become an Intrafleet admin."""
    h = hash_refresh(token)
    inv = (db.scalar(select(Invitation).where(Invitation.token_hash == h))
           or db.scalar(select(PlatformInvitation).where(PlatformInvitation.token_hash == h)))
    # one message for unknown, used, revoked and expired links: nothing to learn by guessing
    if inv is None or inv.accepted_at or inv.revoked_at or _aware(inv.expires_at) < _now():
        raise HTTPException(404, "This invitation link is invalid or has expired. Ask your admin for a new one.")
    return inv


@router.get("/invitations/{token}", tags=["team"])
def view_invite(token: str, db: Session = Depends(get_db)):
    inv = _live_invite(db, token)
    exists = _user_by_email(db, inv.email) is not None
    if isinstance(inv, PlatformInvitation):
        return {"organization": PLATFORM_INVITE_ORG, "email": inv.email, "full_name": inv.full_name,
                "role": "intrafleet_admin", "account_exists": exists}
    org = db.get(Organization, inv.organization_id)
    return {"organization": org.name if org else None, "email": inv.email, "full_name": inv.full_name,
            "role": inv.role.value, "account_exists": exists}


class AcceptIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    full_name: str | None = Field(default=None, max_length=160)


@router.post("/invitations/{token}/accept", tags=["team"])
def accept_invite(token: str, body: AcceptIn, request: Request, response: Response, db: Session = Depends(get_db)):
    from app.api.routes import TOO_MANY_ATTEMPTS, TokenOut, _set_refresh_cookie  # shared with /auth/login

    inv = _live_invite(db, token)
    platform = isinstance(inv, PlatformInvitation)
    user = _user_by_email(db, inv.email)
    if platform and user is not None and db.scalar(select(Membership.id).where(Membership.user_id == user.id)):
        # an Intrafleet admin can't also be a client user: they'd lose their normal client access
        raise HTTPException(409, "This email already uses a client account, so it can't become an Intrafleet admin.")
    if user is not None and user.is_super_admin:  # this would sign them in without their two-step code
        raise HTTPException(409, "This email belongs to an Intrafleet admin, who can't join a client's team.")
    if user is None:
        name = (body.full_name or inv.full_name or "").strip()
        if not name:
            raise HTTPException(422, "Enter your name")
        if len(body.password) < MIN_PASSWORD:
            raise HTTPException(422, f"Choose a password of at least {MIN_PASSWORD} characters")
        user = User(email=inv.email, password_hash=hash_password(body.password), full_name=name)
        db.add(user)
        db.flush()
    else:
        # existing account: joining needs its password, with the same throttle as sign-in
        address = request.client.host if request.client else "?"
        if not login_throttle.sign_in_attempt(address, inv.email):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_ATTEMPTS)
        if not verify_password(body.password, user.password_hash if user.is_active else None):
            raise HTTPException(401, "Wrong password for this account")
        login_throttle.sign_in_ok(address, inv.email)
    if platform:
        user.is_super_admin = True
        org_id, role = None, Role.super_admin
    else:
        if not db.scalar(select(Membership.id).where(Membership.user_id == user.id,
                                                     Membership.organization_id == inv.organization_id)):
            db.add(Membership(user_id=user.id, organization_id=inv.organization_id, role=inv.role))
        org_id, role = inv.organization_id, inv.role
    inv.accepted_at = _now()
    # an admin of their other client may have seen a reset link, and it must not open this one too
    password_reset.cancel_links(db, user.id)
    raw = start_session(db, user.id)
    audit(db, Principal(user.id, org_id, role), "admin_invite_accept" if platform else "invite_accept",
          "invitation", str(inv.id))
    db.commit()
    _set_refresh_cookie(response, raw)
    return TokenOut(access_token=create_access_token(user.id, org_id, role.value), refresh_token=raw)
