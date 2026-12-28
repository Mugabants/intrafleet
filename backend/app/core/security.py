"""Password hashing (Argon2id), JWT issue/verify, refresh-token hashing, in-memory login throttle.

The throttle is per-process; for multi-instance deployments swap `LoginThrottle` for a Redis-backed one.
"""
from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from collections import deque
from datetime import datetime, timedelta, timezone
from threading import Lock

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

_ph = PasswordHasher()
ALGO = "HS256"
ISSUER = "intrafleet"
AUDIENCE = "intrafleet-app"


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


_NOBODY = _ph.hash(secrets.token_urlsafe(32))  # nobody knows this password


def verify_password(pw: str, hashed: str | None) -> bool:
    """Pass None when there is no such account: it takes as long as a wrong password, so timing gives nothing away."""
    try:
        return _ph.verify(hashed or _NOBODY, pw) and hashed is not None
    except (VerifyMismatchError, Exception):
        return False


def create_access_token(user_id: uuid.UUID, org_id: uuid.UUID | None, role: str) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "org": str(org_id) if org_id else None, "role": role,
               "iat": now, "exp": now + timedelta(minutes=s.access_token_minutes), "typ": "access",
               "iss": ISSUER, "aud": AUDIENCE}
    return jwt.encode(payload, s.secret_key, algorithm=ALGO)


def decode_access_token(token: str) -> dict:
    payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGO], issuer=ISSUER, audience=AUDIENCE,
                         options={"require": ["exp", "iat", "sub", "iss", "aud"]})
    if payload.get("typ") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return payload


def new_refresh_token() -> tuple[str, str]:
    """Return (raw token for the client, sha256 hash to store)."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh(raw)


def hash_refresh(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


Limit = tuple[str, int, int]  # key, attempts allowed, seconds


class LoginThrottle:
    """Counts password attempts. An attempt counts from the moment it starts, so guesses sent together can't all
    slip in before the first one fails; a right password takes its attempt back."""

    SWEEP_SECONDS = 60
    LONGEST_SECONDS = 3600  # no limit may use a longer window than this

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._known: set[tuple[str, str]] = set()  # (address, email) that signed in since the last restart
        self._swept = 0.0
        self._lock = Lock()

    def __len__(self) -> int:
        return len(self._hits)

    def attempt(self, limits: list[Limit]) -> bool:
        """Count one attempt against every limit, or refuse it (and count nothing) if any of them is used up."""
        now = time.monotonic()
        with self._lock:
            self._sweep(now)
            for key, allowed, seconds in limits:
                q = self._hits.get(key)
                while q and q[0] <= now - seconds:
                    q.popleft()
                if q and len(q) >= allowed:
                    return False
            for key, _, _ in limits:
                self._hits.setdefault(key, deque()).append(now)
            return True

    def take_back(self, limits: list[Limit]) -> None:
        with self._lock:
            for key, _, _ in limits:
                if self._hits.get(key):
                    self._hits[key].pop()

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def _sweep(self, now: float) -> None:
        if now - self._swept < self.SWEEP_SECONDS:
            return
        self._swept = now
        self._hits = {k: q for k, q in self._hits.items() if q and q[-1] > now - self.LONGEST_SECONDS}

    # ---- signing in ----
    @staticmethod
    def _pair(address: str, email: str) -> str:
        return f"pair:{address}:{email.lower()}"

    def _sign_in_limits(self, address: str, email: str) -> list[Limit]:
        s = get_settings()
        limits = [(self._pair(address, email), s.login_max_attempts, s.login_window_seconds)]
        # Someone who has signed in from this address keeps only their own limit: strangers guessing their password,
        # or others on the same office or mobile network, can't lock them out.
        if (address, email.lower()) not in self._known:
            limits += [(f"address:{address}", s.login_max_per_address, s.login_window_seconds),
                       (f"account:{email.lower()}", s.login_max_per_account, s.login_account_window_seconds)]
        return limits

    def sign_in_attempt(self, address: str, email: str) -> bool:
        return self.attempt(self._sign_in_limits(address, email))

    def password_ok(self, address: str, email: str) -> None:
        """Right password, but the two-step code is still to come: earlier wrong attempts keep counting."""
        self.take_back(self._sign_in_limits(address, email))

    def _code_limits(self, address: str, email: str) -> list[Limit]:
        if (address, email.lower()) in self._known:
            return []  # sign_in_attempt still limits this address
        s = get_settings()
        return [(f"code:{email.lower()}", s.login_max_codes, s.login_code_window_seconds)]

    def code_attempt(self, address: str, email: str) -> bool:
        return self.attempt(self._code_limits(address, email))

    def code_ok(self, address: str, email: str) -> None:
        self.take_back(self._code_limits(address, email))

    def sign_in_ok(self, address: str, email: str) -> None:
        self.take_back(self._sign_in_limits(address, email))
        self.reset(self._pair(address, email))
        self._known.add((address, email.lower()))

    def password_was_reset(self, address: str, email: str) -> None:
        """Guesses at the old password no longer matter, so they shouldn't keep the owner out."""
        self.reset(self._pair(address, email))
        self.reset(f"account:{email.lower()}")


login_throttle = LoginThrottle()
