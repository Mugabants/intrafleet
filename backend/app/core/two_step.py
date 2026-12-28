"""Two-step sign-in for Intrafleet admins: codes from an authenticator app (TOTP, RFC 6238) and recovery codes.

It is on when `User.mfa_secret` is set. A secret that isn't confirmed yet waits in `mfa_pending_secret`, so a phone
being replaced keeps working until the new one does.

Someone who can't open their app can get a code by email. Password reset links go to the same inbox, so after a reset
the next sign-in takes the app or a recovery code (`User.password_by_link`): the inbox alone never opens an account."""
from __future__ import annotations

import base64
import hmac
import re
import secrets
import uuid
import time
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import quote, urlencode

from sqlalchemy import delete, or_, update
from sqlalchemy.orm import Session

from app.core.security import hash_refresh
from app.models import EmailCode, RecoveryCode, User

STEP_SECONDS = 30
RECOVERY_CODES = 10
EMAIL_CODE_MINUTES = 10
Purpose = Literal["sign in", "change"]  # what an emailed code is for; it does nothing else


def current_step() -> int:
    return int(time.time()) // STEP_SECONDS


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    digest = hmac.digest(base64.b32decode(secret), step.to_bytes(8, "big"), "sha1")
    at = digest[-1] & 15
    return f"{(int.from_bytes(digest[at:at + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


def matching_step(secret: str, code: str) -> int | None:
    """Which half minute this code belongs to: now, or one either side for a phone whose clock is a little off."""
    if not re.fullmatch(r"[0-9]{6}", code):
        return None
    now = current_step()
    return next((s for s in (now, now - 1, now + 1) if hmac.compare_digest(code_at(secret, s), code)), None)


def setup_uri(secret: str, email: str) -> str:
    """What the QR code holds."""
    return f"otpauth://totp/{quote(f'Intrafleet:{email}')}?{urlencode({'secret': secret, 'issuer': 'Intrafleet'})}"


def tidy(typed: str) -> str:
    return re.sub(r"[\s-]", "", typed).lower()


def use_code(db: Session, user: User, typed: str) -> Literal["app", "recovery"] | None:
    """Spend a code. Each one works once, also when two requests bring it at the same moment. The caller commits."""
    code = tidy(typed)
    step = matching_step(user.mfa_secret, code) if user.mfa_secret else None
    if step is not None:
        spent = db.execute(update(User).where(
            User.id == user.id, or_(User.mfa_last_step.is_(None), User.mfa_last_step < step)).values(mfa_last_step=step))
        return "app" if spent.rowcount == 1 else None
    spent = db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id,
                                                  RecoveryCode.code_hash == hash_refresh(code)))
    return "recovery" if spent.rowcount == 1 else None


def new_email_code(db: Session, user: User, purpose: Purpose) -> str:
    """A code to email. It replaces the one before. The caller commits."""
    cancel_email_code(db, user.id)
    code = f"{secrets.randbelow(1_000_000):06d}"
    db.add(EmailCode(user_id=user.id, code_hash=_email_hash(user, code, purpose),
                     expires_at=datetime.now(timezone.utc) + timedelta(minutes=EMAIL_CODE_MINUTES)))
    return code


def use_email_code(db: Session, user: User, typed: str, purpose: Purpose) -> bool:
    """Spend an emailed code."""
    if user.password_by_link:
        return False
    spent = db.execute(delete(EmailCode).where(EmailCode.user_id == user.id,
                                               EmailCode.code_hash == _email_hash(user, tidy(typed), purpose),
                                               EmailCode.expires_at > datetime.now(timezone.utc)))
    return spent.rowcount == 1


def cancel_email_code(db: Session, user_id: uuid.UUID) -> None:
    db.execute(delete(EmailCode).where(EmailCode.user_id == user_id))


def _email_hash(user: User, code: str, purpose: Purpose) -> str:
    return hash_refresh(f"{user.id}:{purpose}:{code}")


def new_recovery_codes(db: Session, user: User) -> list[str]:
    """Replace this person's recovery codes. Only their hashes are kept, so this is the one time they can be shown."""
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
    codes = []
    for _ in range(RECOVERY_CODES):
        raw = base64.b32encode(secrets.token_bytes(10)).decode().lower()  # 16 characters
        db.add(RecoveryCode(user_id=user.id, code_hash=hash_refresh(raw)))
        codes.append("-".join(raw[i:i + 4] for i in range(0, 16, 4)))
    return codes


def forget(db: Session, user: User) -> None:
    """Turn it off: the next sign-in needs only the password, and an admin then has to set it up again."""
    user.mfa_secret = user.mfa_pending_secret = user.mfa_last_step = None
    user.password_by_link = False
    cancel_email_code(db, user.id)
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
