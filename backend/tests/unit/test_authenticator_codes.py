"""The authenticator-app codes, checked against the published examples in RFC 6238."""
import base64
from urllib.parse import parse_qs, unquote, urlparse

import pytest

from app.core import two_step

RFC_SECRET = base64.b32encode(b"12345678901234567890").decode()


@pytest.mark.parametrize("seconds,code", [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"),
                                          (1234567890, "005924"), (2000000000, "279037"), (20000000000, "353130")])
def test_codes_match_the_standard(seconds, code):
    assert two_step.code_at(RFC_SECRET, seconds // 30) == code


def test_a_code_is_accepted_half_a_minute_early_or_late_but_no_more(monkeypatch):
    monkeypatch.setattr(two_step, "current_step", lambda: 1000)
    accepted = [s for s in range(995, 1006) if two_step.matching_step(RFC_SECRET, two_step.code_at(RFC_SECRET, s))]
    assert accepted == [999, 1000, 1001]


@pytest.mark.parametrize("typed", ["", "12345", "1234567", "abcdef", "١٢٣٤٥٦", "²²²²²²"])
def test_anything_but_six_plain_digits_is_refused(typed):
    assert two_step.matching_step(RFC_SECRET, typed) is None


def test_every_secret_is_new_and_fits_the_column():
    a, b = two_step.new_secret(), two_step.new_secret()
    assert a != b and len(a) == 32 and len(base64.b32decode(a)) == 20


def test_the_qr_code_address_names_the_app_and_the_account():
    u = urlparse(two_step.setup_uri(RFC_SECRET, "ops+1@x.io"))
    assert (u.scheme, u.netloc, unquote(u.path)) == ("otpauth", "totp", "/Intrafleet:ops+1@x.io")
    assert parse_qs(u.query) == {"secret": [RFC_SECRET], "issuer": ["Intrafleet"]}
