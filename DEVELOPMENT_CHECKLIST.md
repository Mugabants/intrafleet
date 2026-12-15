# Development checklist (status as of 2026-11-13)

Legend: ✅ implemented and verified · 🟡 written, NOT executed · ⬜ not started

## Verified (executed here)
- ✅ Unit conversion (knots→km/h, m→km), Traccar position/trip/stop normalisation, status classification — 12 pytest tests passing against **mocked** fixtures shaped like Traccar's openapi.yaml
- ✅ Analytics engine: avg speed, utilisation, fuel efficiency/cost per km, fuel provenance, anomaly gating, explainable driver score, route adherence
- ✅ All backend modules byte-compile

## Written but NOT run (dependencies could not be installed in the authoring sandbox)
- 🟡 FastAPI app: login (Argon2, throttle, refresh rotation), tenant/RBAC dependencies, vehicles CRUD, live fleet, fuel records/summary, audit log
- 🟡 SQLAlchemy models (orgs, users, memberships, plans, subscriptions, vehicles, drivers, fuel, alerts, audit, refresh tokens)
- 🟡 Tenant-isolation / RBAC / rate-limit integration tests (`backend/tests/integration`)
- 🟡 Traccar REST client (httpx), Dockerfiles
- 🟡 Docker Compose: Traccar 6 on Postgres (own database, created by `deploy/postgres/traccar-db-init.sh`, tested against Postgres 16), Teltonika port 5027 TCP/UDP, admin site local-only. Both compose files validate with `docker compose config`; no container has been started yet
- 🟡 Production override `deploy/docker-compose.prod.yml` + Caddy HTTPS; runbook in `docs/DEPLOY.md`. Not yet run on a server
- 🟡 `backend/scripts/add_tracker.py`: Traccar calls tested against a fake Traccar server; the database half not yet run (no SQLAlchemy in the authoring sandbox)
- ⬜ First real Teltonika (FMC150/FMC650/FMC920) connection, see `docs/TRACKERS.md`
- 🟡 Next.js: landing (with in-browser demo map), login, live map dashboard. Type-checked against real React/MapLibre types and rendered in a headless browser with a mocked API; `next build` not yet run

## Records / admin data entry (added 2026-12-15)
- ✅ API: drivers CRUD, vehicle edit, driver-to-vehicle assignment with history (one vehicle per driver), fuel log list/edit/delete, maintenance log (workshop status syncs the vehicle), other expenses. Tenant-scoped, role-checked (viewer read-only; tracker changes admin-only), audited. 10 integration tests in `backend/tests/integration/test_records.py`
- ✅ UI: `/dashboard/records` with Vehicles, Drivers, Fuel, Maintenance and Expenses tabs. Typechecked and exercised in the browser against the demo data
- ✅ Drivers, Maintenance and Fuel pages, sidebar badges, search and the live map's driver name now read these records. Fuel idle exposure stays sample (needs tracker ignition data)
- ✅ Overview and Reports read records too: KPIs, a needs-attention list (overdue services, expired or expiring licences and insurance, silent trackers), spend by month and category per currency, CSV export. The header bell counts urgent items. Analytics and Routes still use `demoOps` (need trip data and telematics events)
- ✅ Trips: plan, start, mark arrived (time, odometer, delivered/failed drops), cancel, or log past trips (Records → Trips and the Routes page). Routes shows the day's board and 30-day on-time trend; Analytics shows weekly on-time, delivery success, vehicles in use and cost per km, plus on-time by driver and distance by vehicle. Demo seed adds 12 weeks of trips
- ⬜ Idle time, harsh driving and speeding need tracker events (Traccar) and are not shown yet
- ✅ Team page and user invitations: admins invite staff with a one-time link (7 days), change roles and remove members; the invitee sets a password or joins with an existing account
- ⬜ Email delivery for invitations (links are copied and sent by hand for now)
- ⬜ Switching organisation for people who belong to more than one (login uses their first membership)
- ⬜ Trip/route scheduling, receipt uploads

## Not started
- ⬜ Alembic migration (needs `alembic revision --autogenerate` against real Postgres), password reset, MFA, email
- ⬜ Traccar WebSocket relay + reconnect (path/envelope unverified), Celery sync jobs
- 🟡 Live map (MapLibre): polls `/fleet/live` every `NEXT_PUBLIC_LIVE_INTERVAL_MS` (default 5000), glides markers between fixes, session trails, follow mode, status filter, search. Base map: Carto Dark Matter, override with `NEXT_PUBLIC_MAP_STYLE`; falls back to a plain background if tiles fail
- ⬜ Route playback, trips/stops UI, push updates (SSE/WebSocket instead of polling)
- ⬜ Fuel UI, drivers, maintenance, geofences, alerts engine, reports (CSV/XLSX/PDF)
- ⬜ Super-admin portal, plans/billing, payment abstraction, Nginx/HTTPS config
- ⬜ Remaining marketing pages, dark-mode toggle, component/E2E tests, docs (ANALYTICS.md, deployment, backup)

## Open verification items
1. Confirm `/api/socket` path and message shape against the installed Traccar version.
2. Confirm `engineHours` unit before exposing it.
3. Run `alembic revision --autogenerate` and review the migration.
4. Pin dependency versions after a clean install (`^`/`>=` ranges are placeholders; compatibility not checked).
