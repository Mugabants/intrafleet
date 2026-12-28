"""Two-step sign-in for Intrafleet admins: set-up, signing in, recovery codes, resets, and ways around it."""
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.core import two_step
from app.core.security import create_access_token, hash_password
from app.models import AuditLog, Membership, Organization, RecoveryCode, Role, User

API = "/api/v1"
EMAIL = "ops@x.io"
CODE_NEEDED, SETUP_NEEDED = "Two-step code required", "Two-step set-up required"


@pytest.fixture()
def clock(monkeypatch):
    now = SimpleNamespace(step=50_000_000)
    monkeypatch.setattr(two_step, "current_step", lambda: now.step)
    return now


@pytest.fixture()
def ops(site, clock):
    """An Intrafleet admin who hasn't set up two-step sign-in yet."""
    with site.session() as db:
        u = User(email=EMAIL, password_hash=hash_password(site.password), full_name="Ops", is_super_admin=True)
        db.add(u); db.commit()
        return u.id


def login(site, c, code=None, password=None, email=EMAIL):
    body = {"email": email, "password": password or site.password}
    return c.post(f"{API}/auth/login", json=body | ({"code": code} if code is not None else {}))


def bearer(r):
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def enrol(site, clock, c=None):
    """Sign in, scan the QR code and confirm. Returns the secret, the recovery codes and the headers."""
    c = c or site.browser()
    h = bearer(login(site, c))
    secret = c.post(f"{API}/auth/two-step/setup", json={}, headers=h).json()["secret"]
    r = c.post(f"{API}/auth/two-step/confirm", json={"code": two_step.code_at(secret, clock.step)}, headers=h)
    assert r.status_code == 200, r.text
    clock.step += 1  # the next code in the app
    return secret, r.json()["recovery_codes"], h


# ---------- set-up ----------
def test_an_admin_can_do_nothing_until_it_is_set_up(site, ops):
    c = site.browser()
    h = bearer(login(site, c))
    me = c.get(f"{API}/auth/me", headers=h)
    assert me.status_code == 200 and me.json()["two_step"] == "needed"
    with site.session() as db:
        org = db.scalar(select(Organization.id))
    as_client = {"Authorization": f"Bearer {create_access_token(ops, org, 'super_admin')}"}
    for path, headers in (("/platform/clients", h), ("/platform/admins", h), ("/vehicles", as_client)):
        r = c.get(API + path, headers=headers)
        assert (r.status_code, r.json()["detail"]) == (403, SETUP_NEEDED), path


def test_client_users_are_not_asked(site, clock):
    c = site.browser()
    h = bearer(site.sign_in(c))
    assert c.get(f"{API}/auth/me", headers=h).json()["two_step"] == "off"
    assert c.get(f"{API}/vehicles", headers=h).status_code == 200
    assert c.post(f"{API}/auth/two-step/setup", json={}, headers=h).status_code == 403


def test_setting_up_opens_the_app_and_ends_other_sessions(site, ops, clock):
    other = site.browser()
    login(site, other)
    c = site.browser()
    secret, codes, h = enrol(site, clock, c)
    assert c.get(f"{API}/platform/clients", headers=h).status_code == 200
    assert c.get(f"{API}/auth/me", headers=h).json()["two_step"] == "on"
    assert len(codes) == len(set(codes)) == 10
    assert other.post(f"{API}/auth/refresh").status_code == 401
    assert c.post(f"{API}/auth/refresh").status_code == 200
    with site.session() as db:  # only hashes are stored
        stored = db.scalars(select(RecoveryCode.code_hash)).all()
        assert len(stored) == 10 and not set(codes) & set(stored)


def test_a_wrong_code_does_not_finish_the_set_up(site, ops, clock):
    c = site.browser()
    h = bearer(login(site, c))
    assert c.post(f"{API}/auth/two-step/confirm", json={"code": "123456"}, headers=h).status_code == 409  # not started
    secret = c.post(f"{API}/auth/two-step/setup", json={}, headers=h).json()["secret"]
    wrong = two_step.code_at(secret, clock.step + 50)
    assert c.post(f"{API}/auth/two-step/confirm", json={"code": wrong}, headers=h).status_code == 400
    assert c.get(f"{API}/platform/clients", headers=h).status_code == 403


def test_every_set_up_gets_its_own_secret(site, ops):
    """Otherwise someone who saw an unfinished set-up would hold the codes of the finished one."""
    c = site.browser()
    h = bearer(login(site, c))
    seen = {c.post(f"{API}/auth/two-step/setup", json={}, headers=h).json()["secret"] for _ in range(2)}
    assert len(seen) == 2


# ---------- signing in ----------
def test_signing_in_needs_the_code(site, ops, clock):
    secret, _, _ = enrol(site, clock)
    c = site.browser()
    r = login(site, c)
    assert (r.status_code, r.json()["detail"]) == (401, CODE_NEEDED)
    assert not c.cookies
    typed = two_step.code_at(secret, clock.step)
    h = bearer(login(site, c, f"{typed[:3]} {typed[3:]}"))  # typed with a space, as the apps show it
    assert c.get(f"{API}/platform/clients", headers=h).status_code == 200


def test_a_wrong_password_says_nothing_about_the_code(site, ops, clock):
    secret, _, _ = enrol(site, clock)
    r = login(site, site.browser(), two_step.code_at(secret, clock.step), password="wrong")
    assert (r.status_code, r.json()["detail"]) == (401, "Invalid email or password")
    assert login(site, site.browser(), two_step.code_at(secret, clock.step)).status_code == 200  # and didn't use it up


def test_a_code_works_once(site, ops, clock):
    secret, _, _ = enrol(site, clock)
    used_in_set_up = two_step.code_at(secret, clock.step - 1)
    code = two_step.code_at(secret, clock.step)
    assert login(site, site.browser(), used_in_set_up).status_code == 401
    assert login(site, site.browser(), code).status_code == 200
    assert login(site, site.browser(), code).status_code == 401


def test_wrong_codes_are_limited(site, ops, clock):
    secret, _, _ = enrol(site, clock)
    wrong = two_step.code_at(secret, clock.step + 50)
    stranger = site.browser("10.9.9.9")
    # asking for the code step again and again must not clear the count
    seen = []
    for _ in range(8):
        login(site, stranger)
        seen.append(login(site, stranger, wrong).status_code)
    assert seen == [401] * 5 + [429] * 3


def test_wrong_codes_from_many_addresses_are_limited(site, ops, clock):
    secret, _, _ = enrol(site, clock)
    wrong = two_step.code_at(secret, clock.step + 50)
    seen = [login(site, site.browser(f"10.8.0.{n}"), wrong).status_code for n in range(14)]
    assert seen == [401] * 10 + [429] * 4
    # the address this admin signed in from still works
    assert login(site, site.browser(), two_step.code_at(secret, clock.step)).status_code == 200


# ---------- recovery codes ----------
def test_a_recovery_code_signs_in_once(site, ops, clock):
    _, codes, _ = enrol(site, clock)
    assert login(site, site.browser(), codes[0].upper().replace("-", " ")).status_code == 200
    assert login(site, site.browser(), codes[0]).status_code == 401
    assert login(site, site.browser(), codes[1]).status_code == 200


def test_a_recovery_code_only_works_for_its_owner(site, ops, clock):
    _, codes, _ = enrol(site, clock)
    with site.session() as db:
        db.add(User(email="two@x.io", password_hash=hash_password(site.password), full_name="Two",
                    is_super_admin=True, mfa_secret=two_step.new_secret()))
        db.commit()
    assert login(site, site.browser(), codes[0], email="two@x.io").status_code == 401


# ---------- a new phone ----------
def test_a_new_phone_needs_a_code_and_replaces_the_old_one(site, ops, clock):
    old, old_recovery, h = enrol(site, clock)
    c = site.browser()
    setup = lambda body: c.post(f"{API}/auth/two-step/setup", json=body, headers=h)
    assert setup({}).status_code == 400
    assert setup({"code": two_step.code_at(old, clock.step + 50)}).status_code == 400
    new = setup({"code": two_step.code_at(old, clock.step)}).json()["secret"]
    clock.step += 1
    # the old phone keeps working until the new one is confirmed
    assert login(site, site.browser(), two_step.code_at(old, clock.step)).status_code == 200
    r = c.post(f"{API}/auth/two-step/confirm", json={"code": two_step.code_at(new, clock.step)}, headers=h)
    assert r.status_code == 200
    clock.step += 1
    assert login(site, site.browser(), two_step.code_at(old, clock.step)).status_code == 401
    assert login(site, site.browser(), old_recovery[0]).status_code == 401
    assert login(site, site.browser(), two_step.code_at(new, clock.step)).status_code == 200


def test_guessing_the_code_for_a_new_phone_is_limited(site, ops, clock):
    old, _, h = enrol(site, clock)
    c = site.browser()
    wrong = {"code": two_step.code_at(old, clock.step + 50)}
    seen = [c.post(f"{API}/auth/two-step/setup", json=wrong, headers=h).status_code for _ in range(7)]
    assert seen == [400] * 5 + [429] * 2


# ---------- another admin's help ----------
def test_another_admin_can_reset_a_lost_phone(site, ops, clock):
    _, _, h = enrol(site, clock)
    with site.session() as db:
        two = User(email="two@x.io", password_hash=hash_password(site.password), full_name="Two",
                   is_super_admin=True, mfa_secret=two_step.new_secret())
        db.add(two); db.commit(); two_id = two.id
    c = site.browser()
    listed = {a["email"]: a["two_step"] for a in c.get(f"{API}/platform/admins", headers=h).json()["admins"]}
    assert listed == {EMAIL: True, "two@x.io": True}
    assert c.post(f"{API}/platform/admins/{ops}/reset-two-step", headers=h).status_code == 409  # not your own
    assert c.post(f"{API}/platform/admins/{two_id}/reset-two-step", headers=h).status_code == 204
    assert c.post(f"{API}/platform/admins/{site.user_id}/reset-two-step", headers=h).status_code == 404  # a client user
    two_h = bearer(login(site, site.browser(), email="two@x.io"))  # password only, and straight to the set-up
    assert c.get(f"{API}/platform/clients", headers=two_h).json()["detail"] == SETUP_NEEDED
    with site.session() as db:
        assert db.scalar(select(AuditLog).where(AuditLog.action == "two_step_reset")).entity_id == str(two_id)


def test_a_reset_ends_sessions_and_old_recovery_codes(site, ops, clock):
    c = site.browser()
    _, codes, _ = enrol(site, clock, c)
    with site.session() as db:
        two = User(email="two@x.io", password_hash="x", full_name="Two", is_super_admin=True,
                   mfa_secret=two_step.new_secret())
        db.add(two); db.commit(); two_id = two.id
    h = {"Authorization": f"Bearer {create_access_token(two_id, None, 'super_admin')}"}
    assert site.browser().post(f"{API}/platform/admins/{ops}/reset-two-step", headers=h).status_code == 204
    assert c.post(f"{API}/auth/refresh").status_code == 401
    with site.session() as db:
        assert db.scalars(select(RecoveryCode)).all() == []


# ---------- ways around it ----------
def test_an_invitation_does_not_sign_an_admin_in_without_the_code(site, ops, clock):
    enrol(site, clock)
    boss = site.browser()
    h = bearer(site.sign_in(boss))
    token = boss.post(f"{API}/team/invitations", json={"email": EMAIL, "role": "viewer"}, headers=h).json()["token"]
    c = site.browser()
    r = c.post(f"{API}/invitations/{token}/accept", json={"password": site.password})
    assert r.status_code == 409 and not c.cookies
    with site.session() as db:
        assert db.scalar(select(Membership).where(Membership.user_id == ops)) is None


def test_someone_removed_as_admin_keeps_no_old_phone(site, ops, clock):
    enrol(site, clock)
    with site.session() as db:
        two = User(email="two@x.io", password_hash="x", full_name="Two", is_super_admin=True,
                   mfa_secret=two_step.new_secret())
        db.add(two); db.commit(); two_id = two.id
    h = {"Authorization": f"Bearer {create_access_token(two_id, None, 'super_admin')}"}
    assert site.browser().delete(f"{API}/platform/admins/{ops}", headers=h).status_code == 204
    with site.session() as db:
        assert db.get(User, ops).mfa_secret is None and db.scalars(select(RecoveryCode)).all() == []


def test_the_code_never_reaches_the_audit_log(site, ops, clock):
    secret, codes, _ = enrol(site, clock)
    login(site, site.browser(), codes[0])
    login(site, site.browser(), "000000")
    with site.session() as db:
        log = " ".join(f"{a.action} {a.detail}" for a in db.scalars(select(AuditLog)))
    assert "two_step_on" in log and "two_step_wrong_code" in log and "two_step_recovery_code_used" in log
    assert secret not in log and codes[0] not in log and "000000" not in log
