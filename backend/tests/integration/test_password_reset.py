"""Password reset links: asked for on the sign-in page, or sent by an admin."""
import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update

from app.core import password_reset, two_step
from app.core.security import create_access_token, hash_password
from app.models import AuditLog, Membership, Organization, PasswordReset, Role, User

API = "/api/v1"
NEW = "brand-New-Pass-77"
GONE = "This link is invalid or has expired. Ask for a new one."


@pytest.fixture()
def mail(monkeypatch):
    """The emails that would have been sent."""
    sent = []
    monkeypatch.setattr("app.invite_mail.send_email",
                        lambda to, subject, body, **kw: sent.append((to[0], subject, body)) or "sent")
    return sent


def forgot(c, email):
    return c.post(f"{API}/auth/forgot-password", json={"email": email})


def token_in(message):
    return re.search(r"/reset-password/(\S+)", message[2]).group(1)


def use(c, token, password=NEW):
    return c.post(f"{API}/auth/reset-password", json={"token": token, "new_password": password})


def add_user(site, email, org=None, **kw):
    """A user with the usual password; org is the client they belong to."""
    with site.session() as db:
        u = User(email=email, password_hash=hash_password(site.password), full_name=email.split("@")[0].title(), **kw)
        db.add(u); db.flush()
        if org:
            db.add(Membership(user_id=u.id, organization_id=org, role=Role.viewer))
        db.commit()
        return u.id


@pytest.fixture()
def org(site):
    with site.session() as db:
        return db.scalar(select(Organization.id))


def as_user(uid, org, role):
    return {"Authorization": f"Bearer {create_access_token(uid, org, role)}"}


# ---------- forgot password ----------
def test_forgot_password_from_start_to_finish(site, mail):
    old = site.browser()
    assert site.sign_in(old).status_code == 200
    c = site.browser("10.0.0.2")
    assert forgot(c, "Owner@X.io").status_code == 202
    [(to, subject, body)] = mail
    assert to == site.email and "password" in subject.lower() and "1 hour" in body
    token = token_in(mail[0])
    assert c.get(f"{API}/auth/reset-password/{token}").json() == {"email": site.email}
    assert use(c, token).status_code == 204
    assert not c.cookies  # it doesn't sign anyone in: that still takes the password, and an admin's code
    assert site.sign_in(c).status_code == 401
    assert site.sign_in(c, NEW).status_code == 200
    assert old.post(f"{API}/auth/refresh").status_code == 401  # every other browser is signed out
    assert use(c, token, "another-Pass-88").status_code == 404  # works once


def test_the_answer_never_tells_whether_an_account_exists(site, mail):
    add_user(site, "gone@x.io", is_active=False)
    answers = [forgot(site.browser(), e) for e in (site.email, "nobody@x.io", "gone@x.io")]
    assert {(r.status_code, r.text) for r in answers} == {(202, answers[0].text)}
    assert [m[0] for m in mail] == [site.email]


def test_one_inbox_cannot_be_flooded(site, mail):
    answers = [forgot(site.browser(f"10.7.0.{n}"), site.email).status_code for n in range(6)]
    assert answers == [202] * 6 and len(mail) == 3  # and the answer doesn't give the limit away
    use(site.browser(), token_in(mail[0]))  # asking again doesn't break a link that was already sent
    assert site.sign_in(site.browser(), NEW).status_code == 200


def test_one_address_cannot_ask_for_everyone(site, mail):
    c = site.browser("10.7.7.7")
    assert [forgot(c, f"u{n}@x.io").status_code for n in range(22)] == [202] * 20 + [429] * 2


def test_an_expired_link_does_nothing(site, mail):
    forgot(site.browser(), site.email)
    with site.session() as db:
        db.execute(update(PasswordReset).values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))); db.commit()
    c, token = site.browser(), token_in(mail[0])
    for r in (c.get(f"{API}/auth/reset-password/{token}"), use(c, token), use(c, "made-up")):
        assert (r.status_code, r.json()["detail"]) == (404, GONE)
    assert site.sign_in(c).status_code == 200


def test_the_new_password_must_be_long_enough_and_the_link_survives_a_mistake(site, mail):
    forgot(site.browser(), site.email)
    c, token = site.browser(), token_in(mail[0])
    assert use(c, token, "short").status_code == 422
    assert use(c, token).status_code == 204


def test_using_one_link_or_changing_the_password_ends_the_other_links(site, mail):
    c = site.browser()
    forgot(c, site.email); forgot(c, site.email)
    assert use(c, token_in(mail[0])).status_code == 204
    assert use(c, token_in(mail[1])).status_code == 404
    forgot(c, site.email)
    h = {"Authorization": f"Bearer {site.sign_in(c, NEW).json()['access_token']}"}
    c.post(f"{API}/auth/change-password", headers=h, json={"current_password": NEW, "new_password": "third-Pass-9999"})
    assert use(c, token_in(mail[2])).status_code == 404


def test_someone_locked_out_by_wrong_passwords_can_sign_in_after_a_reset(site, mail):
    c = site.browser()
    assert [site.sign_in(c, "wrong").status_code for _ in range(6)][-1] == 429
    forgot(c, site.email)
    use(c, token_in(mail[0]))
    assert site.sign_in(c, NEW).status_code == 200


def test_a_reset_replaces_a_temporary_password(site, mail, org):
    add_user(site, "temp@x.io", org, must_change_password=True)
    forgot(site.browser(), "temp@x.io")
    use(site.browser(), token_in(mail[0]))
    r = site.sign_in(site.browser(), NEW, "temp@x.io")
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert site.browser().get(f"{API}/vehicles", headers=h).status_code == 200


def test_an_intrafleet_admin_still_needs_the_code_after_a_reset(site, mail):
    add_user(site, "ops@x.io", is_super_admin=True, mfa_secret=two_step.new_secret())
    forgot(site.browser(), "ops@x.io")
    assert use(site.browser(), token_in(mail[0])).status_code == 204
    r = site.sign_in(site.browser(), NEW, "ops@x.io")
    assert (r.status_code, r.json()["detail"]) == (401, "Two-step code required")


def test_only_a_hash_is_stored_and_nothing_secret_is_logged(site, mail):
    forgot(site.browser(), site.email)
    token = token_in(mail[0])
    with site.session() as db:
        assert db.scalar(select(PasswordReset.token_hash)) != token
    use(site.browser(), token)
    with site.session() as db:
        rows = db.scalars(select(AuditLog)).all()
    assert {"password_reset_requested", "password_reset"} <= {a.action for a in rows}
    assert not any(token in str(a.detail) or NEW in str(a.detail) for a in rows)


# ---------- sent by a company admin ----------
def reset_member(site, uid, h):
    return site.browser().post(f"{API}/team/members/{uid}/reset-password", headers=h)


def test_a_company_admin_sends_a_link_to_a_member(site, mail, org):
    uid = add_user(site, "driver@x.io", org)
    h = as_user(site.user_id, org, "company_admin")
    r = reset_member(site, uid, h)
    assert r.status_code == 201, r.text
    body = r.json()
    assert (body["email"], body["email_status"]) == ("driver@x.io", "sent")
    assert mail[0][0] == "driver@x.io" and re.search(r"\b4 hours\b", mail[0][2]) and token_in(mail[0]) == body["token"]
    assert site.sign_in(site.browser(), email="driver@x.io").status_code == 200  # nothing changes until it's used
    assert use(site.browser(), body["token"]).status_code == 204
    assert site.sign_in(site.browser(), NEW, "driver@x.io").status_code == 200


def test_admin_link_expires_at_four_hours(site, mail, org, monkeypatch):
    now = datetime.now(timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(password_reset, "datetime", Clock)
    uid = add_user(site, "driver@x.io", org)
    body = reset_member(site, uid, as_user(site.user_id, org, "company_admin")).json()
    expiry = now + timedelta(hours=4)
    assert datetime.fromisoformat(body["expires_at"]) == expiry
    token = body["token"]
    client = site.browser()
    url = f"{API}/auth/reset-password/{token}"
    now = expiry - timedelta(seconds=1)
    assert client.get(url).status_code == 200
    now = expiry
    assert client.get(url).status_code == 404
    assert use(client, token).status_code == 404


def test_who_may_send_a_link(site, mail, org):
    uid, other = add_user(site, "driver@x.io", org), add_user(site, "boss@x.io", org)
    with site.session() as db:
        b = Organization(name="Other", slug="other"); db.add(b); db.commit(); b_id = b.id
    stranger = add_user(site, "stranger@x.io", b_id)
    admin = as_user(site.user_id, org, "company_admin")
    assert reset_member(site, stranger, admin).status_code == 404  # another client's staff
    assert reset_member(site, site.user_id, admin).status_code == 409  # yourself
    for role in (Role.viewer, Role.fleet_manager):
        with site.session() as db:
            db.execute(update(Membership).where(Membership.user_id == other).values(role=role)); db.commit()
        assert reset_member(site, uid, as_user(other, org, role.value)).status_code == 403
    assert reset_member(site, uid, {}).status_code == 401
    assert mail == []


def test_the_link_is_hidden_when_the_account_reaches_further_than_this_client(site, mail, org):
    """One client's admin must not be able to take over an account that also opens another client."""
    uid = add_user(site, "both@x.io", org)
    with site.session() as db:
        b = Organization(name="Other", slug="other"); db.add(b); db.flush()
        db.add(Membership(user_id=uid, organization_id=b.id, role=Role.company_admin)); db.commit()
    r = reset_member(site, uid, as_user(site.user_id, org, "company_admin"))
    assert r.status_code == 201 and r.json()["token"] is None
    assert mail[0][0] == "both@x.io" and token_in(mail[0]) not in r.text


def test_a_link_an_admin_saw_stops_working_when_the_person_joins_another_client(site, mail, org):
    uid = add_user(site, "driver@x.io", org)
    seen = reset_member(site, uid, as_user(site.user_id, org, "company_admin")).json()["token"]
    ops = add_user(site, "ops@x.io", is_super_admin=True, mfa_secret=two_step.new_secret())
    with site.session() as db:
        b = Organization(name="Other", slug="other"); db.add(b); db.commit(); b_id = b.id
    invite = site.browser().post(f"{API}/team/invitations", json={"email": "driver@x.io"},
                                 headers=as_user(ops, b_id, "super_admin")).json()["token"]
    assert site.browser().post(f"{API}/invitations/{invite}/accept", json={"password": site.password}).status_code == 200
    assert use(site.browser(), seen).status_code == 404


def test_an_intrafleet_admin_can_do_it_for_a_client(site, mail, org):
    ops = add_user(site, "ops@x.io", is_super_admin=True, mfa_secret=two_step.new_secret())
    r = reset_member(site, site.user_id, as_user(ops, org, "super_admin"))
    assert r.status_code == 201 and r.json()["token"]
    with site.session() as db:
        log = db.scalar(select(AuditLog).where(AuditLog.action == "password_reset_link"))
        assert log.user_id == ops and log.entity_id == str(site.user_id) and log.detail["as_admin"] is True


# ---------- between Intrafleet admins ----------
def test_an_intrafleet_admin_emails_a_link_to_another_but_never_sees_it(site, mail, org):
    ops = add_user(site, "ops@x.io", is_super_admin=True, mfa_secret=two_step.new_secret())
    two = add_user(site, "two@x.io", is_super_admin=True, mfa_secret=two_step.new_secret())
    h, c = as_user(ops, None, "super_admin"), site.browser()
    r = c.post(f"{API}/platform/admins/{two}/reset-password", headers=h)
    assert r.status_code == 201 and r.json()["token"] is None and token_in(mail[0]) not in r.text
    assert re.search(r"\b4 hours\b", mail[0][2])
    assert c.post(f"{API}/platform/admins/{ops}/reset-password", headers=h).status_code == 409
    assert c.post(f"{API}/platform/admins/{site.user_id}/reset-password", headers=h).status_code == 404
    client_admin = as_user(site.user_id, org, "company_admin")
    assert c.post(f"{API}/platform/admins/{two}/reset-password", headers=client_admin).status_code == 403


def test_the_server_script_also_ends_links_that_were_sent(site, mail, monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import reset_password
    forgot(site.browser(), site.email)
    monkeypatch.setattr("app.db.SessionLocal", site.session)
    monkeypatch.setattr("getpass.getpass", lambda prompt: NEW)
    assert reset_password.main([site.email]) == 0
    assert site.sign_in(site.browser(), NEW).status_code == 200
    assert use(site.browser(), token_in(mail[0]), "someone-Else-99").status_code == 404
