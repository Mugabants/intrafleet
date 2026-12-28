"""An Intrafleet admin changes their own two-step sign-in from inside the app: a new phone, or new recovery codes."""
import re

import pytest
from sqlalchemy import select

from app.core import two_step
from app.core.security import create_access_token, hash_password
from app.models import AuditLog, User

API = "/api/v1/auth/two-step"
EMAIL = "ops@x.io"


@pytest.fixture()
def mail(monkeypatch):
    """The emails that would have been sent."""
    sent = []
    monkeypatch.setattr("app.invite_mail.send_email",
                        lambda to, subject, body, **kw: sent.append((to[0], subject, body)) or "sent")
    return sent


@pytest.fixture()
def ops(site):
    """An Intrafleet admin with an authenticator app and ten recovery codes, signed in."""
    with site.session() as db:
        u = User(email=EMAIL, password_hash=hash_password(site.password), full_name="Ops", is_super_admin=True,
                 mfa_secret=two_step.new_secret())
        db.add(u); db.flush()
        codes = two_step.new_recovery_codes(db, u)
        db.commit()
        return u.id, codes


def headers(ops):
    return {"Authorization": f"Bearer {create_access_token(ops[0], None, 'super_admin')}"}


def secret_of(site, ops):
    with site.session() as db:
        return db.get(User, ops[0]).mfa_secret


def app_code(site, ops):
    return two_step.code_at(secret_of(site, ops), two_step.current_step())


def code_in(message):
    return re.search(r"\b(\d{6})\b", message[2]).group(1)


def ask(site, c, ops, password=None):
    return c.post(f"{API}/email-code", json={"password": password or site.password}, headers=headers(ops))


def login(site, code):
    return site.browser().post("/api/v1/auth/login", json={"email": EMAIL, "password": site.password, "code": code})


def test_it_says_how_many_recovery_codes_are_left(site, ops):
    c = site.browser()
    assert c.get(API, headers=headers(ops)).json() == {"on": True, "recovery_codes_left": 10}
    assert login(site, ops[1][0]).status_code == 200
    assert c.get(API, headers=headers(ops)).json()["recovery_codes_left"] == 9


def test_a_new_phone_with_the_password_and_an_emailed_code(site, ops, mail):
    """For an admin who lost the phone and the recovery codes."""
    c, old = site.browser(), secret_of(site, ops)
    assert ask(site, c, ops).status_code == 204
    assert mail[0][0] == EMAIL and "10 minutes" in mail[0][2]
    new = c.post(f"{API}/setup", json={"code": code_in(mail[0])}, headers=headers(ops)).json()["secret"]
    assert secret_of(site, ops) == old  # the old phone works until the new one is confirmed
    r = c.post(f"{API}/confirm", json={"code": two_step.code_at(new, two_step.current_step())}, headers=headers(ops))
    assert r.status_code == 200 and secret_of(site, ops) == new
    assert mail[-1][0] == EMAIL and "two-step" in mail[-1][1].lower()  # and the owner hears about it
    assert new not in mail[-1][2]


def test_the_email_takes_the_password_again(site, ops, mail):
    """A browser left signed in, with the inbox open next to it, is not enough."""
    c = site.browser()
    assert [ask(site, c, ops, "wrong").status_code for _ in range(7)] == [400] * 5 + [429] * 2
    assert mail == []


def test_a_sign_in_code_does_not_change_anything_and_the_other_way_round(site, ops, mail):
    """Someone tricked into reading out one kind of code gives nothing else away."""
    c = site.browser()
    c.post("/api/v1/auth/login/email-code", json={"email": EMAIL, "password": site.password})
    for path in ("setup", "recovery-codes"):
        assert c.post(f"{API}/{path}", json={"code": code_in(mail[-1])}, headers=headers(ops)).status_code == 400
    ask(site, c, ops)
    assert login(site, code_in(mail[-1])).status_code == 401


def test_an_emailed_code_is_refused_after_a_reset_by_email(site, ops, mail):
    with site.session() as db:
        db.get(User, ops[0]).password_by_link = True; db.commit()
    r = ask(site, site.browser(), ops)
    assert r.status_code == 409 and mail == []


@pytest.mark.parametrize("way", ["app", "recovery", "email"])
def test_new_recovery_codes_replace_the_old_ones(site, ops, mail, way):
    c = site.browser()
    if way == "email":
        ask(site, c, ops)
    code = {"app": lambda: app_code(site, ops), "recovery": lambda: ops[1][0], "email": lambda: code_in(mail[-1])}[way]()
    r = c.post(f"{API}/recovery-codes", json={"code": code}, headers=headers(ops))
    assert r.status_code == 200, r.text
    new = r.json()["recovery_codes"]
    assert len(set(new)) == 10 and not set(new) & set(ops[1])
    assert login(site, ops[1][1]).status_code == 401
    assert login(site, new[0]).status_code == 200


def test_new_recovery_codes_need_a_right_code(site, ops, mail):
    c = site.browser()
    wrong = [c.post(f"{API}/recovery-codes", json={"code": "nope"}, headers=headers(ops)).status_code for _ in range(7)]
    assert wrong == [400] * 5 + [429] * 2
    assert c.post(f"{API}/recovery-codes", json={}, headers=headers(ops)).status_code == 422
    assert c.get(API, headers=headers(ops)).json()["recovery_codes_left"] == 10


def test_only_for_people_who_have_it(site, ops, mail):
    c = site.browser()
    client = {"Authorization": f"Bearer {site.sign_in(c).json()['access_token']}"}
    with site.session() as db:
        u = User(email="new@x.io", password_hash=hash_password(site.password), full_name="New", is_super_admin=True)
        db.add(u); db.commit(); new = {"Authorization": f"Bearer {create_access_token(u.id, None, 'super_admin')}"}
    for path, body in (("email-code", {"password": site.password}), ("recovery-codes", {"code": "123456"})):
        assert c.post(f"{API}/{path}", json=body, headers=client).status_code == 403
        assert c.post(f"{API}/{path}", json=body, headers=new).status_code in (403, 409)
        assert c.post(f"{API}/{path}", json=body).status_code == 401
    assert mail == []


def test_changes_are_logged_without_the_codes(site, ops, mail):
    c = site.browser()
    ask(site, c, ops)
    code = code_in(mail[-1])
    new = c.post(f"{API}/recovery-codes", json={"code": code}, headers=headers(ops)).json()["recovery_codes"]
    with site.session() as db:
        rows = db.scalars(select(AuditLog)).all()
    assert {"two_step_email_code_sent", "two_step_new_recovery_codes"} <= {a.action for a in rows}
    assert not any(code in str(a.detail) or n in str(a.detail) for a in rows for n in new)
