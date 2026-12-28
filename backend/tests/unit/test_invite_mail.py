"""The email that carries an invitation link."""
from datetime import datetime, timezone

import pytest

from app import invite_mail
from app.core.config import Settings


@pytest.fixture()
def outbox(monkeypatch):
    sent = []

    def fake(to, subject, body, sender):
        sent.append({"to": to, "subject": subject, "body": body, "sender": sender})
        return "sent"

    monkeypatch.setattr(invite_mail, "send_email", fake)
    monkeypatch.setattr(invite_mail, "get_settings", lambda: Settings(app_url="https://app.example.com/"))
    return sent


def send(**kw):
    return invite_mail.send_invite(**{"email": "rudo@zim.co.zw", "name": "Rudo", "organization": "Zim Haulage",
                                      "token": "tok-123", "expires_at": datetime(2027, 1, 5, tzinfo=timezone.utc), **kw})


def test_email_has_the_link_the_company_and_the_expiry(outbox):
    assert send() == "sent"
    mail = outbox[0]
    assert mail["to"] == ["rudo@zim.co.zw"] and mail["sender"] == "Intrafleet"
    assert "Zim Haulage" in mail["subject"]
    assert "https://app.example.com/invite/tok-123\n" in mail["body"]
    assert "Hello Rudo," in mail["body"] and "5 January 2027" in mail["body"]


def test_name_is_optional(outbox):
    send(name=None)
    assert outbox[0]["body"].startswith("Hello,\n")


def test_line_breaks_in_names_cannot_break_the_subject(outbox):
    send(organization="Zim\r\nBcc: x@evil.io")
    assert outbox[0]["subject"] == "Invitation to join Zim Bcc: x@evil.io"


def test_reset_email_has_the_link_and_how_long_it_works(outbox):
    assert invite_mail.send_reset(email="rudo@zim.co.zw", name="Rudo\r\nM", token="tok-9", hours=1) == "sent"
    mail = outbox[0]
    assert mail["to"] == ["rudo@zim.co.zw"] and mail["sender"] == "Intrafleet"
    assert "https://app.example.com/reset-password/tok-9\n" in mail["body"]
    assert mail["body"].startswith("Hello Rudo M,\n") and "expires in 1 hour." in mail["body"]


def test_code_email_has_the_code_and_a_warning(outbox):
    assert invite_mail.send_code(email="rudo@zim.co.zw", name="Rudo", code="012345", minutes=10) == "sent"
    mail = outbox[0]
    assert "sign-in code is 012345\n" in mail["body"] and "10 minutes" in mail["body"]
    assert "012345" not in mail["subject"] and "someone knows your password" in mail["body"]
