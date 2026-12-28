"""The small store that keeps finished replay days."""
from app.usage.saved import Saved


def test_the_least_recently_used_goes_first():
    s = Saved(limit=2, seconds=60)
    s.put("a", "1")
    s.put("b", "2")
    assert s.get("a") == "1"  # now b is the one left longest
    s.put("c", "3")
    assert (s.get("a"), s.get("b"), s.get("c")) == ("1", None, "3")


def test_an_old_entry_is_forgotten(monkeypatch):
    now = [0.0]
    monkeypatch.setattr("app.usage.saved.monotonic", lambda: now[0])
    s = Saved(limit=2, seconds=60)
    s.put("a", "1")
    now[0] = 59
    assert s.get("a") == "1"  # reading it doesn't make it younger
    now[0] = 60
    assert s.get("a") is None
