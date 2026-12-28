"""The in-memory guess limiter."""
from concurrent.futures import ThreadPoolExecutor

from app.core import security
from app.core.security import LoginThrottle


def test_attempts_are_allowed_again_after_the_window(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(security.time, "monotonic", lambda: now[0])
    t = LoginThrottle()
    assert [t.attempt([("k", 2, 60)]) for _ in range(3)] == [True, True, False]
    now[0] += 61
    assert t.attempt([("k", 2, 60)])


def test_guesses_sent_at_the_same_moment_all_count():
    t = LoginThrottle()
    with ThreadPoolExecutor(20) as pool:
        allowed = list(pool.map(lambda _: t.attempt([("k", 5, 60)]), range(200)))
    assert sum(allowed) == 5


def test_a_refused_attempt_is_not_counted_against_the_other_limits():
    t = LoginThrottle()
    t.attempt([("pair", 1, 60), ("address", 2, 60)])
    assert not t.attempt([("pair", 1, 60), ("address", 2, 60)])
    assert t.attempt([("address", 2, 60)])


def test_old_entries_are_forgotten(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(security.time, "monotonic", lambda: now[0])
    t = LoginThrottle()
    for n in range(5000):
        t.attempt([(f"k{n}", 5, 60)])
    now[0] += 3600
    t.attempt([("new", 5, 60)])
    assert len(t) < 10
