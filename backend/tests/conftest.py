"""Tests never send real email, whatever backend/.env holds: an environment variable beats the file."""
import os

import pytest

os.environ["SMTP_PASSWORD"] = ""


@pytest.fixture(autouse=True)
def _fresh_sign_in_limits():
    """The sign-in limits live in memory: one test's wrong passwords must not block the next test."""
    from app.core.security import login_throttle
    login_throttle.__init__()  # back to empty
