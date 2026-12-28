"""Setting up two-step sign-in, moving it to a new phone, and new recovery codes. Signing in with a code is part of
/auth/login."""
from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, platform_admin
from app.api.routes import TOO_MANY_ATTEMPTS, _set_refresh_cookie, email_a_code
from app.core import two_step
from app.core.config import get_settings
from app.core.security import login_throttle, verify_password
from app.core.sessions import end_all_sessions, start_session
from app.db import get_db
from app.invite_mail import send_two_step_changed
from app.models import RecoveryCode, User

router = APIRouter(prefix="/auth/two-step", tags=["auth"])


def _limited(name: str, user: User, check: Callable[[], bool], wrong: str) -> None:
    """Run a check that someone could try to guess their way through."""
    s = get_settings()
    limit = [(f"{name}:{user.id}", s.login_max_attempts, s.login_window_seconds)]
    if not login_throttle.attempt(limit):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_ATTEMPTS)
    if not check():
        raise HTTPException(400, wrong)
    login_throttle.take_back(limit)


def _prove(db: Session, user: User, code: str) -> None:
    """A stolen session must not be enough to change two-step sign-in, so every change takes a code."""
    _limited("two-step", user,
             lambda: bool(two_step.use_code(db, user, code)) or two_step.use_email_code(db, user, code, "change"),
             "That code is wrong or already used. Enter the next one.")


@router.get("")
def state(p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    left = db.scalar(select(func.count()).select_from(RecoveryCode).where(RecoveryCode.user_id == p.user_id))
    return {"on": True, "recovery_codes_left": left}  # without it, platform_admin refuses this page


class EmailCodeIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)


@router.post("/email-code", status_code=204)
def email_code(body: EmailCodeIn, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    """A code for someone who can't open their app. It takes the password again, so a browser left signed in with the
    inbox open next to it isn't enough."""
    user = db.get(User, p.user_id)
    _limited("two-step-password", user, lambda: verify_password(body.password, user.password_hash), "That password is wrong")
    email_a_code(db, user, "change")


class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)


@router.post("/recovery-codes")
def new_recovery_codes(body: CodeIn, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    user = db.get(User, p.user_id)
    _prove(db, user, body.code)
    codes = two_step.new_recovery_codes(db, user)
    audit(db, p, "two_step_new_recovery_codes", "user", str(user.id))
    db.commit()
    return {"recovery_codes": codes}


class SetupIn(BaseModel):
    code: str | None = Field(default=None, max_length=40)  # only needed to replace a phone


@router.post("/setup")
def setup(body: SetupIn, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    """A new secret to scan. Nothing changes until it is confirmed with a code from the app."""
    user = db.get(User, p.user_id)
    if user.mfa_secret:
        _prove(db, user, body.code or "")
    # always a new secret: one that was shown before may have been seen by someone else
    user.mfa_pending_secret = two_step.new_secret()
    db.commit()
    return {"secret": user.mfa_pending_secret, "uri": two_step.setup_uri(user.mfa_pending_secret, user.email)}


@router.post("/confirm")
def confirm(body: CodeIn, response: Response, later: BackgroundTasks, p: Principal = Depends(platform_admin),
            db: Session = Depends(get_db)):
    """Turn it on with the first code. Not rate limited: whoever calls this was just given the secret itself."""
    user = db.get(User, p.user_id)
    if not user.mfa_pending_secret:
        raise HTTPException(409, "Start the set-up again")
    step = two_step.matching_step(user.mfa_pending_secret, two_step.tidy(body.code))
    if step is None:
        raise HTTPException(400, "That code isn't right. Enter the newest one, and check that your phone's time is "
                                 "set automatically.")
    user.mfa_secret, user.mfa_pending_secret, user.mfa_last_step = user.mfa_pending_secret, None, step
    codes = two_step.new_recovery_codes(db, user)
    end_all_sessions(db, user.id)  # sessions that began with only a password; this browser gets a new one
    raw = start_session(db, user.id)
    audit(db, p, "two_step_on", "user", str(user.id))
    db.commit()
    _set_refresh_cookie(response, raw)
    later.add_task(send_two_step_changed, email=user.email, name=user.full_name)
    return {"recovery_codes": codes}
