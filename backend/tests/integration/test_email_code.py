"""An Intrafleet admin who can't open their authenticator app gets a code by email instead."""
import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.core import two_step
from app.core.security import create_access_token, hash_password
from app.models import AuditLog, EmailCode, RecoveryCode, User

API = "/api/v1"
EMAIL = "ops@x.io"
NEW = "brand-New-Pass-77"


@pytest.fixture()
def mail(monkeypatch):
    """The emails that would have been sent."""
    sent = []
    monkeypatch.setattr("app.invite_mail.send_email",
                        lambda to, subject, body, **kw: sent.append((to[0], subject, body)) or "sent")
    return sent


@pytest.fixture()
def ops(site):
    """An Intrafleet admin with an authenticator app."""
    with site.session() as db:
        u = User(email=EMAIL, password_hash=hash_password(site.password), full_name="Ops", is_super_admin=True,
                 mfa_secret=two_step.new_secret())
        db.add(u); db.commit()
        return u.id


def ask(site, c, password=None, email=EMAIL):
    return c.post(f"{API}/auth/login/email-code", json={"email": email, "password": password or site.password})


def login(site, c, code, password=None, email=EMAIL):
    return c.post(f"{API}/auth/login", json={"email": email, "password": password or site.password, "code": code})


def code_in(message):
    return re.search(r"\b(\d{6})\b", message[2]).group(1)


def other_than(code):
    return f"{(int(code) + 1) % 1_000_000:06d}"


def app_code(site, uid):
    with site.session() as db:
        return two_step.code_at(db.get(User, uid).mfa_secret, two_step.current_step())


def reset_by_link(site, mail):
    """Choose a new password through the emailed link."""
    c = site.browser()
    c.post(f"{API}/auth/forgot-password", json={"email": EMAIL})
    token = re.search(r"/reset-password/(\S+)", mail[-1][2]).group(1)
    assert c.post(f"{API}/auth/reset-password", json={"token": token, "new_password": NEW}).status_code == 204


def test_signing_in_with_an_emailed_code(site, ops, mail):
    c = site.browser()
    assert ask(site, c).status_code == 204
    [(to, subject, body)] = mail
    code = code_in(mail[0])
    assert to == EMAIL and "10 minutes" in body and code not in subject  # subjects show on locked screens
    assert not c.cookies
    r = login(site, c, f"{code[:3]} {code[3:]}")
    assert r.status_code == 200, r.text
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert c.get(f"{API}/platform/clients", headers=h).status_code == 200
    assert login(site, site.browser(), code).status_code == 401  # works once


def test_the_password_comes_first(site, ops, mail):
    r = ask(site, site.browser(), password="wrong")
    assert (r.status_code, r.json()["detail"]) == (401, "Invalid email or password")
    assert ask(site, site.browser(), email="nobody@x.io").json() == r.json()
    assert mail == []


def test_guessing_passwords_here_is_limited_like_signing_in(site, ops, mail):
    c = site.browser("10.9.9.9")
    assert [ask(site, c, password="wrong").status_code for _ in range(7)] == [401] * 5 + [429] * 2


def test_people_without_two_step_get_no_code(site, ops, mail):
    assert ask(site, site.browser(), email=site.email).status_code == 409
    assert mail == []


def test_an_old_code_does_nothing(site, ops, mail):
    ask(site, site.browser())
    with site.session() as db:
        db.execute(update(EmailCode).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))); db.commit()
    assert login(site, site.browser(), code_in(mail[0])).status_code == 401


def test_a_new_code_replaces_the_one_before(site, ops, mail):
    ask(site, site.browser()); ask(site, site.browser())
    first, second = map(code_in, mail)
    if first != second:
        assert login(site, site.browser(), first).status_code == 401
    assert login(site, site.browser(), second).status_code == 200


def test_the_code_only_works_for_its_owner(site, ops, mail):
    with site.session() as db:
        db.add(User(email="two@x.io", password_hash=hash_password(site.password), full_name="Two",
                    is_super_admin=True, mfa_secret=two_step.new_secret())); db.commit()
    ask(site, site.browser())
    assert login(site, site.browser(), code_in(mail[0]), email="two@x.io").status_code == 401


def test_wrong_codes_and_emails_are_limited(site, ops, mail):
    c = site.browser()
    assert [ask(site, c).status_code for _ in range(7)] == [204] * 5 + [429] * 2
    assert len(mail) == 5
    stranger, wrong = site.browser("10.9.9.9"), other_than(code_in(mail[-1]))
    assert [login(site, stranger, wrong).status_code for _ in range(7)] == [401] * 5 + [429] * 2


def test_an_email_that_fails_is_said_plainly(site, ops, monkeypatch):
    monkeypatch.setattr("app.invite_mail.send_email", lambda *a, **kw: "failed")
    r = ask(site, site.browser())
    assert r.status_code == 503 and "recovery code" in r.json()["detail"]


# ---------- the inbox alone must never be enough ----------
def test_after_a_reset_by_email_the_code_cannot_come_by_email_too(site, ops, mail):
    reset_by_link(site, mail)
    sent = len(mail)
    r = ask(site, site.browser(), password=NEW)
    assert r.status_code == 409 and "recovery code" in r.json()["detail"] and len(mail) == sent
    # signing in once with the app shows it is really them, and emailed codes work again
    assert login(site, site.browser(), app_code(site, ops), password=NEW).status_code == 200
    assert ask(site, site.browser(), password=NEW).status_code == 204
    assert login(site, site.browser(), code_in(mail[-1]), password=NEW).status_code == 200


def test_a_recovery_code_also_shows_it_is_really_them(site, ops, mail):
    with site.session() as db:
        codes = two_step.new_recovery_codes(db, db.get(User, ops)); db.commit()
    reset_by_link(site, mail)
    assert login(site, site.browser(), codes[0], password=NEW).status_code == 200
    assert ask(site, site.browser(), password=NEW).status_code == 204


def test_a_code_sent_before_the_reset_stops_working(site, ops, mail):
    ask(site, site.browser())
    code = code_in(mail[0])
    reset_by_link(site, mail)
    assert login(site, site.browser(), code, password=NEW).status_code == 401


def test_an_emailed_code_cannot_replace_the_authenticator_app(site, ops, mail):
    ask(site, site.browser())
    h = {"Authorization": f"Bearer {create_access_token(ops, None, 'super_admin')}"}
    r = site.browser().post(f"{API}/auth/two-step/setup", json={"code": code_in(mail[0])}, headers=h)
    assert r.status_code == 400


def test_the_code_is_stored_as_a_hash_and_never_logged(site, ops, mail):
    ask(site, site.browser())
    code = code_in(mail[0])
    with site.session() as db:
        assert code not in db.scalar(select(EmailCode.code_hash))
    login(site, site.browser(), code)
    with site.session() as db:
        rows = db.scalars(select(AuditLog)).all()
        assert db.scalars(select(EmailCode)).all() == [] and db.scalars(select(RecoveryCode)).all() == []
    assert {"two_step_email_code_sent", "two_step_email_code_used"} <= {a.action for a in rows}
    assert not any(code in str(a.detail) for a in rows)
