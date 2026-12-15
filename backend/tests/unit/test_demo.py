import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from app.demo import simulate_live


def _vs(n):
    return [SimpleNamespace(id=uuid.uuid4(), registration=f"R{i}", name=f"V{i}") for i in range(n)]


def test_demo_records_are_flagged_and_cover_statuses():
    out = simulate_live(_vs(5), datetime(2026, 11, 13, 12, 0, tzinfo=timezone.utc))
    assert all(r["is_demo"] is True for r in out)
    assert [r["status"] for r in out] == ["moving", "moving", "parked", "idling", "offline"]
    assert out[4]["speed_kmh"] is None and out[4]["ignition"] is None  # offline: nothing claimed
    assert out[0]["speed_kmh"] > 3 and -18.5 < out[0]["lat"] < -17.2
