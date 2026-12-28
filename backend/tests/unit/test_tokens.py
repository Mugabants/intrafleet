"""Access tokens: only complete ones, made by this app for this app, are accepted."""
import os

os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production-0123456789")

import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import create_access_token, decode_access_token


def signed(**changes):
    good = jwt.decode(create_access_token(uuid.uuid4(), None, "viewer"), options={"verify_signature": False})
    claims = {k: v for k, v in {**good, **changes}.items() if v is not None}
    return jwt.encode(claims, get_settings().secret_key, algorithm="HS256")


def test_own_token_is_accepted():
    assert decode_access_token(signed())["role"] == "viewer"


@pytest.mark.parametrize("changes", [
    {"exp": None}, {"sub": None}, {"iat": None}, {"iss": None}, {"aud": None},
    {"iss": "another-app"}, {"aud": "another-app"}, {"typ": "refresh"},
    {"exp": datetime.now(timezone.utc) - timedelta(minutes=5)},
], ids=str)
def test_incomplete_or_foreign_token_is_refused(changes):
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(signed(**changes))
