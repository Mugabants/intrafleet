# Intrafleet Tech — Architecture

## Components
- **frontend/** Next.js (App Router, TypeScript, Tailwind). Talks only to the FastAPI backend.
- **backend/** FastAPI + SQLAlchemy 2 + Alembic. Owns auth, tenancy, RBAC, analytics, Traccar adapter.
- **PostgreSQL** business data. GPS history stays in Traccar; we store only device mapping, trip summaries, and aggregates.
- **Redis/Celery** sync jobs, alert evaluation, scheduled reports.
- **Traccar** GPS engine. Credentials live only in backend env vars.
- **Nginx** reverse proxy (HTTPS termination in production).

## Traccar facts (verified against Traccar's published openapi.yaml, Nov 2026)
| Item | Verified value |
|---|---|
| Auth | HTTP Basic, or Bearer token (`POST /api/session/token` returns a token) |
| Speed | **knots** (`Position.speed`, report `maxSpeed`/`averageSpeed`) |
| Distance | **meters** (report `distance`) |
| Duration | **seconds** (trip/stop reports) |
| Position timestamps | `deviceTime`, `fixTime`, `serverTime` (ISO 8601) |
| Device status | `online` / `offline` / `unknown`, plus `lastUpdate`, `positionId` |
| Reports | `/reports/route`, `/summary`, `/trips`, `/stops`, `/events` (`from`,`to` required) |
| Fuel | `spentFuel` litres in reports, only meaningful when device/attributes provide it |

**Not verified:** the `/api/socket` WebSocket path and message envelope (the spec text I could read did not include it), and the unit of `engineHours`. Both must be checked against a live Traccar before the WebSocket relay is trusted. See DEVELOPMENT_CHECKLIST.md.

## Tenancy model
Every tenant table carries `organization_id`. Every request resolves a `Principal` (user, role, org) from the JWT; repositories filter by `principal.organization_id`. Super admins act on an org only through explicit `/platform/*` routes. A Traccar device is reachable only through a `vehicles` row belonging to the caller's org, so one tenant can never request another tenant's device ids.

## Data honesty rules (enforced in code)
- Fuel records carry `source` = `measured | estimated | purchased`.
- Analytics return `None` ("Unavailable") when inputs are missing; never zero-fill.
- Connectivity is derived from Traccar `status`/`lastUpdate`, never from fix time alone; ignition comes only from a position attribute when present.
- Demo data must be flagged `is_demo=true` and labelled in the UI.
