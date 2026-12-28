"""Signing in must take as long for an unknown email as for a real one, or the time tells which accounts exist."""
from time import perf_counter

from app.models import User


def quickest(site, email):
    def once(n):
        c = site.browser(f"10.1.{len(email)}.{n}")
        start = perf_counter()
        assert site.sign_in(c, "wrong", email).status_code == 401
        return perf_counter() - start
    return min(once(n) for n in range(5))


def test_unknown_email_takes_as_long_as_a_wrong_password(site):
    site.sign_in(site.browser())  # warm up
    assert quickest(site, "nobody-here@x.io") > 0.6 * quickest(site, site.email)


def test_switched_off_account_takes_as_long_too(site):
    site.sign_in(site.browser())
    known = quickest(site, site.email)
    with site.session() as db:
        db.get(User, site.user_id).is_active = False
        db.commit()
    assert quickest(site, "OWNER@x.io") > 0.6 * known
