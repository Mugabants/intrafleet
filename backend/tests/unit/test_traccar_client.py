"""The Traccar client is made on every API request, so making one must be cheap."""
import os

os.environ.setdefault("SECRET_KEY", "test-secret-key-not-for-production-0123456789")

import ssl

from app.traccar import client as tc


def test_clients_share_one_certificate_setup(monkeypatch):
    calls = []
    real = ssl.create_default_context

    def counting(*a, **k):
        calls.append(1)
        return real(*a, **k)

    monkeypatch.setattr(tc.ssl, "create_default_context", counting)
    tc._ssl_context.cache_clear()
    for _ in range(3):
        tc.TraccarClient(base_url="http://127.0.0.1:8082/api", token="t")
    assert len(calls) == 1
