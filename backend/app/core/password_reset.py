"""One-time links for choosing a new password, asked for on the sign-in page or sent by an admin."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.security import hash_refresh, new_refresh_token
from app.models import PasswordReset, User

ASKED_HOURS = 1
FROM_ADMIN_HOURS = 4


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def new_link(db: Session, user: User, hours: int) -> tuple[str, datetime]:
    """Store a link and return its token and expiry. The caller commits. Links sent earlier keep working until one is
    used: otherwise anyone could break someone's link by asking for another."""
    now = datetime.now(timezone.utc)
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user.id, PasswordReset.expires_at < now))
    raw, hashed = new_refresh_token()
    expires_at = now + timedelta(hours=hours)
    db.add(PasswordReset(user_id=user.id, token_hash=hashed, expires_at=expires_at))
    return raw, expires_at


def owner(db: Session, token: str) -> User | None:
    """Whose link this is. None if it is unknown, used or expired, or the account is switched off."""
    link = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == hash_refresh(token)))
    if link is None or _aware(link.expires_at) <= datetime.now(timezone.utc):
        return None
    user = db.get(User, link.user_id)
    return user if user is not None and user.is_active else None


def spend(db: Session, token: str) -> User | None:
    """Use up a link, and every other link of that person. Works once, also when two requests bring it together."""
    user = owner(db, token)
    if user is None:
        return None
    if db.execute(delete(PasswordReset).where(PasswordReset.token_hash == hash_refresh(token))).rowcount != 1:
        return None
    cancel_links(db, user.id)
    return user


def cancel_links(db: Session, user_id: uuid.UUID) -> None:
    db.execute(delete(PasswordReset).where(PasswordReset.user_id == user_id))
