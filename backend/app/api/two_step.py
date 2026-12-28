"""Setting up two-step sign-in, and moving it to a new phone. Signing in with a code is part of /auth/login."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, platform_admin
from app.api.routes import TOO_MANY_ATTEMPTS, _set_refresh_cookie
from app.core import two_step
from app.core.config import get_settings
from app.core.security import login_throttle
from app.core.sessions import end_all_sessions, start_session
from app.db import get_db
from app.models import User

router = APIRouter(prefix="/auth/two-step", tags=["auth"])


class SetupIn(BaseModel):
    code: str | None = Field(default=None, max_length=40)  # only needed to replace a phone


@router.post("/setup")
def setup(body: SetupIn, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    """A new secret to scan. Nothing changes until it is confirmed with a code from the app."""
    user = db.get(User, p.user_id)
    if user.mfa_secret:
        s = get_settings()
        guess_limit = [(f"two-step:{user.id}", s.login_max_attempts, s.login_window_seconds)]
        if not login_throttle.attempt(guess_limit):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_ATTEMPTS)
        if not two_step.use_code(db, user, body.code or ""):
            raise HTTPException(400, "Enter a new code from your current app, or a recovery code")
        login_throttle.take_back(guess_limit)
    # always a new secret: one that was shown before may have been seen by someone else
    user.mfa_pending_secret = two_step.new_secret()
    db.commit()
    return {"secret": user.mfa_pending_secret, "uri": two_step.setup_uri(user.mfa_pending_secret, user.email)}


class ConfirmIn(BaseModel):
    code: str = Field(min_length=1, max_length=40)


@router.post("/confirm")
def confirm(body: ConfirmIn, response: Response, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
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
    return {"recovery_codes": codes}
