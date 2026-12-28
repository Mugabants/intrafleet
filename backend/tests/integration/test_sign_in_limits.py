"""Guessing passwords is limited per address and per account, not only per address-and-account pair."""
API = "/api/v1"


def bearer(r):
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_one_address_cannot_try_many_accounts(site):
    c = site.browser()
    codes = [site.sign_in(c, "wrong", f"user{n}@x.io").status_code for n in range(40)]
    assert codes[:30] == [401] * 30
    assert codes[30:] == [429] * 10


def test_many_addresses_cannot_guess_one_account(site):
    codes = [site.sign_in(site.browser(f"10.0.1.{n}"), "wrong").status_code for n in range(25)]
    assert codes[:20] == [401] * 20
    assert codes[20:] == [429] * 5


def test_owner_can_still_sign_in_from_a_known_address_while_others_guess(site):
    home = site.browser("10.0.9.9")
    assert site.sign_in(home).status_code == 200
    for n in range(25):
        site.sign_in(site.browser(f"10.0.1.{n}"), "wrong")
    assert site.sign_in(home).status_code == 200


def test_signing_in_does_not_clear_the_address_limit(site):
    """Someone with an account of their own can't use it to keep guessing other people's."""
    c = site.browser()
    codes = []
    for n in range(40):
        codes.append(site.sign_in(c, "wrong", f"user{n}@x.io").status_code)
        if n % 10 == 9 and codes[-1] == 401:
            assert site.sign_in(c).status_code == 200
    assert codes[-5:] == [429] * 5


def test_changing_password_is_limited(site):
    c = site.browser()
    h = bearer(site.sign_in(c))

    def change(current):
        return c.post(f"{API}/auth/change-password", headers=h,
                      json={"current_password": current, "new_password": "another-Pass-77"}).status_code

    assert [change(f"guess-{n}") for n in range(5)] == [400] * 5
    assert change(site.password) == 429


def test_invitation_password_check_shares_the_account_limit(site):
    from datetime import timedelta

    from app.core.security import new_refresh_token
    from app.models import Invitation, Organization, Role, utcnow
    raw, hashed = new_refresh_token()
    with site.session() as db:
        org = Organization(name="Other", slug="other")
        db.add(org); db.flush()
        db.add(Invitation(organization_id=org.id, email=site.email, role=Role.viewer, token_hash=hashed,
                          invited_by=site.user_id, expires_at=utcnow() + timedelta(days=1)))
        db.commit()
    codes = [site.browser(f"10.0.2.{n}").post(f"{API}/invitations/{raw}/accept", json={"password": "wrong"}).status_code
             for n in range(22)]
    assert codes == [401] * 20 + [429] * 2
