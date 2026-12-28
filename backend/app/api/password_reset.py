"""Forgot password: ask for a link by email, then choose a new password with it. No sign-in needed.
Admins send the same links from /team/members and /platform/admins."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit
from app.api.routes import TOO_MANY_ATTEMPTS
from app.core import password_reset as links, two_step
from app.core.security import hash_password, login_throttle
from app.core.sessions import end_all_sessions
from app.db import get_db
from app.invite_mail import send_reset
from app.models import User

router = APIRouter(prefix="/auth", tags=["auth"])

HOUR = 3600
PER_ADDRESS, PER_INBOX = 20, 3  # links asked for in an hour
GONE = "This link is invalid or has expired. Ask for a new one."  # one message, so there is nothing to learn by guessing


class ForgotIn(BaseModel):
    email: EmailStr


@router.post("/forgot-password", status_code=202)
def forgot_password(body: ForgotIn, request: Request, later: BackgroundTasks, db: Session = Depends(get_db)):
    """Always the same answer. The account is only looked up afterwards, so the time taken gives nothing away either."""
    address = request.client.host if request.client else "?"
    if not login_throttle.attempt([(f"forgot:{address}", PER_ADDRESS, HOUR)]):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_ATTEMPTS)
    later.add_task(_email_link, db.get_bind(), body.email.lower())
    return {"detail": "If there is an account for this email, a link is on its way."}


def _email_link(engine: Engine, email: str) -> None:
    with Session(engine) as db:
        user = db.scalar(select(User).where(func.lower(User.email) == email, User.is_active.is_(True)))
        if user is None or not login_throttle.attempt([(f"forgot-inbox:{email}", PER_INBOX, HOUR)]):
            return
        token, _ = links.new_link(db, user, links.ASKED_HOURS)
        audit(db, None, "password_reset_requested", "user", str(user.id))
        to, name = user.email, user.full_name
        db.commit()  # before the email, so the link in it always works
    send_reset(email=to, name=name, token=token, hours=links.ASKED_HOURS)


@router.get("/reset-password/{token}")
def view_link(token: str, db: Session = Depends(get_db)):
    user = links.owner(db, token)
    if user is None:
        raise HTTPException(404, GONE)
    return {"email": user.email}


class ResetIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=10, max_length=256)


@router.post("/reset-password", status_code=204)
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    """Set the new password. This doesn't sign anyone in, so an Intrafleet admin's two-step code is still needed."""
    user = links.spend(db, body.token)
    if user is None:
        raise HTTPException(404, GONE)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.password_by_link = True  # so an Intrafleet admin's code can't come from the same inbox
    two_step.cancel_email_code(db, user.id)
    end_all_sessions(db, user.id)
    audit(db, None, "password_reset", "user", str(user.id))
    db.commit()
    login_throttle.password_was_reset(request.client.host if request.client else "?", user.email)


def send_link_from_admin(db: Session, p: Principal, user: User, may_see_link: bool) -> dict:
    """Email someone a link. The admin gets it too, to pass on by hand, only when `may_see_link`: whoever holds the
    link can take over the account."""
    token, expires_at = links.new_link(db, user, links.FROM_ADMIN_HOURS)
    audit(db, p, "password_reset_link", "user", str(user.id))
    to, name = user.email, user.full_name
    db.commit()
    return {"email": to, "expires_at": expires_at.isoformat(), "token": token if may_see_link else None,
            "email_status": send_reset(email=to, name=name, token=token, hours=links.FROM_ADMIN_HOURS)}
