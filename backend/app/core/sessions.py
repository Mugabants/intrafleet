"""Signed-in browsers. Each sign-in starts a session: a chain of single-use refresh tokens that share a `family`.

A token that was already used and comes back later was copied, so the whole session ends. Right after a renewal it
is only a second tab or a repeated request, and that is just refused."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_refresh, new_refresh_token
from app.models import RefreshToken

SAME_MOMENT = timedelta(seconds=30)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def start_session(db: Session, user_id: uuid.UUID, family: uuid.UUID | None = None) -> str:
    """Store a new refresh token and return it. The caller commits."""
    raw, hashed = new_refresh_token()
    db.add(RefreshToken(user_id=user_id, token_hash=hashed, family=family or uuid.uuid4(),
                        expires_at=datetime.now(timezone.utc) + timedelta(days=get_settings().refresh_token_days)))
    return raw


def end_all_sessions(db: Session, user_id: uuid.UUID) -> None:
    db.execute(update(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked.is_(False))
               .values(revoked=True))


def family_of(token: RefreshToken) -> uuid.UUID:
    return token.family or token.id  # tokens from before sessions had a family start their own


def use_token(db: Session, raw: str) -> RefreshToken | None:
    """Spend a refresh token. None if it is unknown, expired or already used (the caller then answers 401)."""
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh(raw)))
    if token is None or token.revoked or _aware(token.expires_at) < datetime.now(timezone.utc):
        return None
    # Two requests that overlap may both spend it: reloading a page that is still loading does that, and refusing the
    # second signed people out. Both new tokens are in the same family, so a copy is still caught when it comes back.
    token.revoked = True
    return token


def end_copied_session(db: Session, raw: str) -> uuid.UUID | None:
    """If this used token belongs to a session that has moved on, end that session and return whose it was."""
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh(raw)))
    if token is None or not token.revoked:
        return None
    live = (RefreshToken.user_id == token.user_id, RefreshToken.family == family_of(token),
            RefreshToken.revoked.is_(False))
    renewed_at = db.scalar(select(func.max(RefreshToken.created_at)).where(*live))
    if renewed_at is None or datetime.now(timezone.utc) - _aware(renewed_at) < SAME_MOMENT:
        return None
    db.execute(update(RefreshToken).where(*live).values(revoked=True))
    return token.user_id
