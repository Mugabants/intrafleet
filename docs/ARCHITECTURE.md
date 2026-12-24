# Intrafleet architecture

The short version: what the parts are and the rules they follow. [CODE-ROADMAP.md](CODE-ROADMAP.md) has the detail,
module by module.

## Components

- **frontend/**: Next.js (App Router, TypeScript, Tailwind). It gets its data only from the backend. The map background
  comes straight from CARTO.
- **backend/**: FastAPI and SQLAlchemy 2. Owns sign-in, tenancy, roles, alerts, distance figures and everything that
  talks to Traccar.
- **Background jobs**: three loops inside the backend process, for alerts (every 30 seconds), distance (2 minutes) and
  last road (1 minute). There is no separate worker or queue, so run exactly one backend process.
- **PostgreSQL**: business data. GPS history stays in Traccar; the app keeps only what it works out from it, such as
  daily distance, last road and alerts. `python -m app.init_db` creates missing tables and columns; there is no
  migration tool.
- **Traccar 6**: the GPS engine, with its own database on the same Postgres server. Its credentials live only in the
  backend's settings.
- **Caddy**: HTTPS and routing in production. `/api/*` goes to the backend, everything else to the frontend.

## Traccar facts (from Traccar's openapi.yaml, Nov 2026)

| Item | Value |
|---|---|
| Auth | HTTP Basic, or Bearer token (`POST /api/session/token` returns a token) |
| Speed | **knots** (`Position.speed`, report `maxSpeed`/`averageSpeed`) |
| Distance | **meters** (report `distance`) |
| Duration | **seconds** (trip/stop reports) |
| Position timestamps | `deviceTime`, `fixTime`, `serverTime` (ISO 8601) |
| Device status | `online` / `offline` / `unknown`, plus `lastUpdate`, `positionId` |
| Position history | `/positions` with `deviceId`, `from` and `to` |
| Reports | `/reports/route`, `/summary`, `/trips`, `/stops`, `/events` (`from`,`to` required) |
| Fuel | `spentFuel` litres in reports, only meaningful when device/attributes provide it |

**The app doesn't use Traccar's trip and summary reports.** On a real FMC920 the summary gave a top speed of 0 and the
trip report timed out, so distance, speed and drives are worked out from the positions (`backend/app/usage/tracks.py`).

**Not verified, and not used:** the `/api/socket` WebSocket and the unit of `engineHours`. The website polls every 5
seconds instead. Check both against a live Traccar before building on them.

## Tenancy model

- Nearly every business table carries `organization_id`. The few that don't, such as `vehicle_zones` and the job
  bookmarks, belong to a vehicle or user that does the scoping.
- Every request gets a `Principal` (user, client, role) from the access token, and the role is read again from the
  database each time. Every query in a client route filters by `p.org_id`.
- Intrafleet admins manage clients through `/platform/*`. To work inside one they use "View as client", which gives them
  a token for that client; anything they change there is logged as done by an admin.
- A tracker is reachable only through a `vehicles` row of the caller's own client, and only from the time that client
  got it. Only Intrafleet admins can link trackers.

## Data honesty rules

- Missing inputs give `None`, shown as "Unavailable", never zero.
- Every refuel carries a `source`. Refuels entered in the app are `purchased`; `measured` and `estimated` are reserved
  for sensors and calculations that don't exist yet.
- Online or offline comes from Traccar's device status, never from the age of the GPS fix alone. A parked vehicle with
  the ignition off counts as parked for up to 70 minutes between reports, because trackers sleep.
- Ignition comes only from the tracker. Without it a stationary vehicle is "parked", never "idling".
- Simulated positions carry `is_demo=true` and are labelled on screen. Idle time on the Fuel page is still sample data,
  and says so.
