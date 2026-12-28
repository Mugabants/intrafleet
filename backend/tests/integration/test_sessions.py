"""Sessions end when they should: after a password change, for a switched-off account, and when a used token returns."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from sqlalchemy import select, update

from app.api.routes import REFRESH_COOKIE
from app.models import RefreshToken, User

API = "/api/v1"


def refresh(c):
    return c.post(f"{API}/auth/refresh")


def with_cookie(site, token):
    c = site.browser("10.0.7.7")
    c.cookies.set(REFRESH_COOKIE, token, path="/api/v1/auth")
    return c


def later(site, seconds=120):
    """As if every token so far had been issued that much earlier."""
    with site.session() as db:
        for t in db.scalars(select(RefreshToken)):
            t.created_at -= timedelta(seconds=seconds)
        db.commit()


def change_password(site, c, token):
    return c.post(f"{API}/auth/change-password", headers={"Authorization": f"Bearer {token}"},
                  json={"current_password": site.password, "new_password": "another-Pass-77"})


def test_changing_the_password_signs_out_every_other_browser(site):
    here, elsewhere = site.browser(), site.browser("10.0.0.2")
    token = site.sign_in(here).json()["access_token"]
    site.sign_in(elsewhere)
    assert change_password(site, here, token).status_code == 204
    assert refresh(elsewhere).status_code == 401
    assert refresh(here).status_code == 200, "the browser that changed it stays signed in"


def test_the_token_from_before_a_password_change_stops_working(site):
    c = site.browser()
    token = site.sign_in(c).json()["access_token"]
    old = c.cookies.get(REFRESH_COOKIE)
    change_password(site, c, token)
    assert refresh(with_cookie(site, old)).status_code == 401


def test_a_used_token_coming_back_ends_that_session(site):
    """A copied cookie: whoever uses it second gives the copy away, and both lose the session."""
    c, other_device = site.browser(), site.browser("10.0.0.2")
    site.sign_in(c)
    site.sign_in(other_device)
    copied = c.cookies.get(REFRESH_COOKIE)
    assert refresh(c).status_code == 200
    later(site)
    assert refresh(with_cookie(site, copied)).status_code == 401
    assert refresh(c).status_code == 401
    assert refresh(other_device).status_code == 200, "the person's other devices are left alone"


def test_two_tabs_renewing_together_do_not_sign_the_person_out(site):
    c = site.browser()
    site.sign_in(c)
    same = c.cookies.get(REFRESH_COOKIE)
    assert refresh(c).status_code == 200
    assert refresh(with_cookie(site, same)).status_code == 401  # the slower tab, moments later
    assert refresh(c).status_code == 200


def test_sessions_from_before_this_update_are_covered_too(site):
    c = site.browser()
    site.sign_in(c)
    with site.session() as db:
        db.execute(update(RefreshToken).values(family=None))
        db.commit()
    copied = c.cookies.get(REFRESH_COOKIE)
    assert refresh(c).status_code == 200
    later(site)
    assert refresh(with_cookie(site, copied)).status_code == 401
    assert refresh(c).status_code == 401


def test_switched_off_account_cannot_renew(site):
    c = site.browser()
    site.sign_in(c)
    with site.session() as db:
        db.get(User, site.user_id).is_active = False
        db.commit()
    assert refresh(c).status_code == 401


def test_a_quick_reload_that_renews_twice_at_once_keeps_the_person_signed_in(tmp_path):
    """Reloading while the page still loads sends the same token twice, and the browser may only see one answer."""
    from uuid import uuid4

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.core.sessions import start_session, use_token
    from app.models import Base
    eng = create_engine(f"sqlite:///{tmp_path / 'two.db'}")
    Base.metadata.create_all(eng)
    with Session(eng) as db:
        raw = start_session(db, uuid4())
        db.commit()
    with Session(eng) as first, Session(eng) as second:
        assert use_token(first, raw) is not None
        assert use_token(second, raw) is not None, "both had started before either was finished"
        second.rollback()
        first.commit()
    with Session(eng) as after:
        assert use_token(after, raw) is None
