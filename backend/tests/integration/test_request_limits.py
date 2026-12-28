"""Requests that are too big are refused before they are read, and refusals never repeat what was sent."""
import pytest

API = "/api/v1"
MB = 1024 * 1024


def test_huge_sign_in_is_refused(site):
    r = site.browser().post(f"{API}/auth/login", json={"email": "a@x.io", "password": "x" * (2 * MB)})
    assert r.status_code == 413
    assert len(r.content) < 500


def test_huge_request_without_a_declared_size_is_refused(site):
    def chunks():
        for _ in range(40):
            yield b"x" * (64 * 1024)
    r = site.browser().post(f"{API}/auth/login", content=chunks(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_normal_requests_still_work(site):
    assert site.sign_in(site.browser()).status_code == 200


def test_refused_form_does_not_repeat_the_password(site):
    r = site.browser().post(f"{API}/auth/login", json={"email": "not-an-email", "password": "my-Secret-Pass-1",
                                                       "organization_id": "my-Secret-Pass-1"})
    assert r.status_code == 422
    assert "my-Secret-Pass-1" not in r.text
    assert {e["loc"][-1] for e in r.json()["detail"]} == {"email", "organization_id"}
    assert all(e["msg"] for e in r.json()["detail"])


@pytest.mark.parametrize("path,body", [
    ("/fuel", {"litres": 10, "purchased_at": "2026-12-01T08:00:00Z"}),
    ("/maintenance", {"kind": "service", "description": "Oil", "performed_on": "2026-12-01"}),
])
def test_notes_have_a_length_limit(site, path, body):
    c = site.browser()
    h = {"Authorization": f"Bearer {site.sign_in(c).json()['access_token']}"}
    vid = c.post(f"{API}/vehicles", json={"registration": "ABC 1234"}, headers=h).json()["id"]
    r = c.post(f"{API}{path}", json={**body, "vehicle_id": vid, "notes": "n" * 5000}, headers=h)
    assert r.status_code == 422
    assert "notes" in [e["loc"][-1] for e in r.json()["detail"]]
