"""Sending alert emails through Gmail SMTP. A fake SMTP class stands in for the network."""
import logging
import smtplib

import pytest

from app.alerts import mailer
from app.core.config import Settings

SECRET = "abcd efgh ijkl mnop"


class FakeSMTP:
    instances: list["FakeSMTP"] = []
    fail_login = False

    def __init__(self, host, port, timeout=None):
        self.host, self.port, self.calls, self.sent = host, port, [], []
        FakeSMTP.instances.append(self)

    def __enter__(self): return self
    def __exit__(self, *a): return False
    def starttls(self, context=None): self.calls.append("starttls")

    def login(self, user, pw):
        self.calls.append(("login", user, pw))
        if FakeSMTP.fail_login:
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    def send_message(self, msg): self.sent.append(msg)


@pytest.fixture(autouse=True)
def reset(monkeypatch):
    FakeSMTP.instances, FakeSMTP.fail_login = [], False
    monkeypatch.setattr(mailer, "get_settings", lambda: Settings(smtp_user="intrafleet4@gmail.com", smtp_password=SECRET))


def test_not_configured_without_password(monkeypatch):
    monkeypatch.setattr(mailer, "get_settings", lambda: Settings(smtp_user="intrafleet4@gmail.com", smtp_password=""))
    assert mailer.send_email(["a@x.io"], "S", "B", smtp_factory=FakeSMTP) == "not_configured"
    assert FakeSMTP.instances == []


def test_no_recipients():
    assert mailer.send_email([], "S", "B", smtp_factory=FakeSMTP) == "no_recipients"


def test_sends_with_starttls_and_login():
    assert mailer.send_email(["a@x.io", "b@x.io"], "Speeding: AEH 2879", "Body", smtp_factory=FakeSMTP) == "sent"
    s = FakeSMTP.instances[0]
    assert (s.host, s.port) == ("smtp.gmail.com", 587)
    assert s.calls == ["starttls", ("login", "intrafleet4@gmail.com", SECRET)]
    msg = s.sent[0]
    assert msg["To"] == "a@x.io, b@x.io" and msg["Subject"] == "Speeding: AEH 2879"
    assert "intrafleet4@gmail.com" in msg["From"] and msg.get_content().strip() == "Body"


def test_failure_returns_failed_and_hides_password(caplog):
    FakeSMTP.fail_login = True
    with caplog.at_level(logging.WARNING):
        assert mailer.send_email(["a@x.io"], "S", "B", smtp_factory=FakeSMTP) == "failed"
    assert "failed" in caplog.text.lower() and SECRET not in caplog.text


def test_sender_name_can_be_set():
    mailer.send_email(["a@x.io"], "S", "B", smtp_factory=FakeSMTP, sender="Intrafleet")
    assert FakeSMTP.instances[0].sent[0]["From"] == "Intrafleet <intrafleet4@gmail.com>"
