"""Server-side Traccar REST client. Credentials never leave the backend.

Endpoints/params verified against Traccar's openapi.yaml: /devices, /positions, /reports/{route,summary,trips,stops,events}
(from/to required, ISO 8601), /session/token, Basic or Bearer auth.
NOT yet verified against a live server: WebSocket relay (see relay.py) and engineHours units.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import ssl
from functools import lru_cache

import certifi
import httpx

from app.core.config import get_settings


class TraccarError(Exception):
    """maybe_sent: the connection broke after a command went out, so the tracker may have got it."""
    def __init__(self, message: str, maybe_sent: bool = False) -> None:
        super().__init__(message)
        self.maybe_sent = maybe_sent


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


@lru_cache(maxsize=1)
def _ssl_context() -> ssl.SSLContext:
    """Loading the certificate store takes ~0.25 s and blocks the server; do it once, not per request."""
    return ssl.create_default_context(cafile=certifi.where())


class TraccarClient:
    def __init__(self, base_url: str | None = None, token: str | None = None,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        s = get_settings()
        self.base_url = (base_url or s.traccar_base_url).rstrip("/")
        headers = {"Accept": "application/json"}
        auth = None
        tok = token if token is not None else s.traccar_token
        if tok:
            headers["Authorization"] = f"Bearer {tok}"
        elif s.traccar_email:
            auth = httpx.BasicAuth(s.traccar_email, s.traccar_password)
        self._http = httpx.AsyncClient(base_url=self.base_url, headers=headers, auth=auth,
                                       timeout=httpx.Timeout(15.0), transport=transport,
                                       verify=_ssl_context())

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        try:
            r = await self._http.get(path, params=params)
        except httpx.HTTPError as e:  # do not leak URL/credentials in message
            raise TraccarError(f"Traccar unreachable: {type(e).__name__}") from None
        if r.status_code in (401, 403):
            raise TraccarError("Traccar rejected credentials")
        if r.status_code >= 400:
            raise TraccarError(f"Traccar error {r.status_code}")
        return r.json()

    async def _send(self, method: str, path: str, json: dict) -> Any:
        try:
            r = await self._http.request(method, path, json=json)
        except httpx.HTTPError as e:  # do not leak URL/credentials in message
            raise TraccarError(f"Traccar unreachable: {type(e).__name__}") from None
        if r.status_code in (401, 403):
            raise TraccarError("Traccar rejected credentials")
        if r.status_code >= 400:
            raise TraccarError(f"Traccar error {r.status_code}")
        return r.json()

    async def send_command(self, device_id: int, data: str, queue: bool = True) -> str:
        """Send a text command (e.g. Teltonika setparam) over the tracker's data link: "sent", or "queued" until
        the tracker next connects. With queue=False a tracker that isn't connected is an error instead."""
        attributes = {"data": data} if queue else {"data": data, "noQueue": True}
        try:
            r = await self._http.post("/commands/send",
                                      json={"deviceId": device_id, "type": "custom", "attributes": attributes})
        except httpx.HTTPError as e:
            raise TraccarError(f"Traccar unreachable: {type(e).__name__}",
                               maybe_sent=not isinstance(e, (httpx.ConnectError, httpx.ConnectTimeout))) from None
        if r.status_code in (401, 403):
            raise TraccarError("Traccar rejected credentials")
        if r.status_code >= 400:
            raise TraccarError(f"Traccar error {r.status_code}")
        return "queued" if r.status_code == 202 else "sent"

    async def find_device(self, imei: str) -> dict | None:
        found = await self._get("/devices", {"uniqueId": imei}) or []
        return found[0] if found else None

    async def create_device(self, imei: str, name: str, model: str | None) -> dict:
        return await self._send("POST", "/devices", {"name": name, "uniqueId": imei, "model": model or None,
                                                     "category": "car"})

    async def devices(self) -> list[dict]:
        return await self._get("/devices")

    async def positions(self, device_ids: list[int] | None = None) -> list[dict]:
        """Latest positions. Per spec, WebSocket is preferred for live data; this is for initial load/fallback."""
        if not device_ids:
            return await self._get("/positions")
        return await self._get("/positions", {"deviceId": device_ids})

    async def position_history(self, device_id: int, start: datetime, end: datetime) -> list[dict]:
        return await self._get("/positions", {"deviceId": device_id, "from": _iso(start), "to": _iso(end)})

    async def _report(self, kind: str, device_ids: list[int], start: datetime, end: datetime,
                      extra: dict | None = None) -> list[dict]:
        if not device_ids:
            return []
        params = {"deviceId": device_ids, "from": _iso(start), "to": _iso(end), **(extra or {})}
        return await self._get(f"/reports/{kind}", params)

    async def trips(self, ids, start, end): return await self._report("trips", ids, start, end)
    async def stops(self, ids, start, end): return await self._report("stops", ids, start, end)
    async def summary(self, ids, start, end): return await self._report("summary", ids, start, end)
    async def route(self, ids, start, end): return await self._report("route", ids, start, end)
    async def events(self, ids, start, end, types: list[str] | None = None):
        return await self._report("events", ids, start, end, {"type": types or ["%"]})  # per spec, '%' matches all types
