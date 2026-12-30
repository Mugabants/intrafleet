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


def _answering(handler):
    import httpx
    c = tc.TraccarClient(base_url="http://traccar.test/api", token="t")
    c._http = httpx.AsyncClient(base_url=c.base_url, transport=httpx.MockTransport(handler))
    return c


def test_a_command_can_be_sent_now_or_not_at_all():
    import asyncio
    import json

    import httpx
    import pytest
    seen = []

    def handler(request):
        seen.append(json.loads(request.content)["attributes"])
        return httpx.Response(200, json={})
    assert asyncio.run(_answering(handler).send_command(1, "setdigout 1", queue=False)) == "sent"
    assert asyncio.run(_answering(handler).send_command(1, "setdigout 0")) == "sent"
    assert seen == [{"data": "setdigout 1", "noQueue": True}, {"data": "setdigout 0"}]

    with pytest.raises(tc.TraccarError) as e:  # Traccar's answer when the tracker isn't connected
        asyncio.run(_answering(lambda r: httpx.Response(400)).send_command(1, "x", queue=False))
    assert e.value.maybe_sent is False


def test_an_unanswered_command_may_have_gone_out():
    import asyncio

    import httpx
    import pytest
    for error, maybe in ((httpx.ReadTimeout, True), (httpx.ConnectError, False)):
        def handler(request):
            raise error("x")
        with pytest.raises(tc.TraccarError) as e:
            asyncio.run(_answering(handler).send_command(1, "x"))
        assert e.value.maybe_sent is maybe
