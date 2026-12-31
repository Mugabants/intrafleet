# Intrafleet code roadmap

How the code works, where the important modules are, and what depends on what. Written from the code as of 28 December 2026.

For setting it up see the [README](../README.md), for servers [DEPLOY.md](DEPLOY.md), for a tour of the screens
[WALKTHROUGH.md](WALKTHROUGH.md).

**Contents**

1. [The system in one page](#1-the-system-in-one-page)
2. [Where things are](#2-where-things-are)
3. [Backend: layers and dependencies](#3-backend-layers-and-dependencies)
4. [Backend: the important modules](#4-backend-the-important-modules)
5. [Background jobs](#5-background-jobs)
6. [Database](#6-database)
7. [Frontend](#7-frontend)
8. [Main flows, step by step](#8-main-flows-step-by-step)
9. [Rules the code relies on](#9-rules-the-code-relies-on)
10. [Where to change what](#10-where-to-change-what)
11. [Outside libraries](#11-outside-libraries)
12. [Tests](#12-tests)
13. [Loose ends](#13-loose-ends)

---

## 1. The system in one page

Trackers in the vehicles report to **Traccar**, a separate open-source GPS server. Intrafleet never talks to a tracker
directly. It asks Traccar for positions, combines them with its own business data (clients, vehicles, drivers, trips,
costs), and serves the result to the website.

```mermaid
flowchart LR
    T[Vehicle trackers] -->|"port 5027"| TR[Traccar]
    B[Browser] -->|HTTPS| C[Caddy]
    C -->|"/api/*"| API[Backend: FastAPI]
    C -->|everything else| W[Frontend: Next.js]
    API -->|"REST: positions, history, commands"| TR
    API --> DB[("Postgres: intrafleet")]
    TR --> TDB[("Postgres: traccar")]
    API -->|SMTP| M[Gmail]
    B -.->|map background| CARTO[CARTO map tiles]
```

| Part | Does | Defined in |
| --- | --- | --- |
| Frontend | All screens. Runs in the browser and holds no secrets | [frontend/](../frontend) |
| Backend | Sign-in, permissions, business data, alerts, distance figures. The only part that talks to Traccar | [backend/](../backend) |
| Traccar | Receives tracker data and keeps all GPS history | image `traccar/traccar:6` in [docker-compose.yml](../docker-compose.yml) |
| Postgres | Two separate databases in one server: the app's and Traccar's | [docker-compose.yml](../docker-compose.yml) |
| Caddy | HTTPS and routing. Production only | [deploy/Caddyfile](../deploy/Caddyfile) |

Three things to know first:

- **GPS history stays in Traccar.** The app's database keeps only what it works out from it: daily distance, last road,
  and alerts.
- **The website polls.** It asks for live positions every 5 seconds. There is no push connection.
- **The background jobs run inside the backend process.** There is no separate worker, so run exactly one backend
  process. Two would each run the checks and could send every alert twice.

---

## 2. Where things are

```
backend/
  app/
    main.py          starts the API: registers routes, starts the background jobs
    models.py        every database table
    db.py            database connection and session
    init_db.py       creates tables and adds new columns; runs on every start
    core/            settings, passwords and tokens, shared input types, unit conversion
    api/             the HTTP routes, one file per area
    traccar/         talking to Traccar, and turning its data into our own shape
    alerts/          speeding, zone and town rules, the job that runs them, email, tracker texts
    engine/          when an engine may be cut off, what the tracker's answer means, repeating unanswered commands
    usage/           distance, driving time, top speed, and splitting a day into drives
    roads/           which road a position is on, and the last road driven
    places/          which town or district a position is in
    analytics/       formulas for fuel, scores and so on (mostly unused, see section 13)
    demo.py          simulated vehicles for DEMO_MODE
    invite_mail.py   the emails with a link or a code
  scripts/           run by hand: make an admin, add a tracker, rebuild the map data
  tests/             unit (pure logic) and integration (API and database)
frontend/src/
  app/               one folder per page (Next.js App Router)
  components/        maps, charts, page shell, record forms, admin tabs
  lib/               API client, data hooks, calculations
deploy/              production settings, Caddy, backups, server setup
docs/                this file and the guides
```

Files worth reading first, in this order:

1. [backend/app/models.py](../backend/app/models.py): the vocabulary of the whole system
2. [backend/app/api/deps.py](../backend/app/api/deps.py): who may see what
3. [backend/app/traccar/normalise.py](../backend/app/traccar/normalise.py): what a "position" is, and what counts as moving
4. [backend/app/api/routes.py](../backend/app/api/routes.py): sign-in and the live fleet
5. [backend/app/alerts/runner.py](../backend/app/alerts/runner.py): the pattern every background job follows
6. [frontend/src/lib/api.ts](../frontend/src/lib/api.ts): how every screen reaches the backend

---

## 3. Backend: layers and dependencies

Dependencies point downwards. Lower layers know nothing about the ones above.

```mermaid
flowchart TD
    main[main.py]
    subgraph entry [Routes]
        api["api/*"]
    end
    subgraph jobs [Background jobs]
        ar["alerts.runner + alerts.zone_runner"]
        ur[usage.runner]
        rr[roads.runner]
        er[engine.runner]
    end
    subgraph pure ["Rules: pure logic, no database or network"]
        sp["alerts.speeding, geofence, towns"]
        tk[usage.tracks]
        lr[roads.last_road]
        lk["roads.lookup, places.lookup"]
    end
    subgraph base [Foundations]
        tc[traccar.client]
        tn[traccar.normalise]
        md["models, db"]
        co["core/*"]
    end

    main --> api
    main --> ar
    main --> ur
    main --> rr
    main --> er
    api --> ur
    api --> rr
    api --> tk
    api --> lk
    api --> tc
    api --> md
    rr --> ur
    er --> api
    rr --> lr
    ar --> sp
    ar --> lk
    ur --> tk
    lr --> tk
    lr --> lk
    ar --> tc
    ur --> tc
    rr --> tc
    er --> tc
    ar --> md
    ur --> md
    rr --> md
    er --> md
    sp --> tn
    tk --> tn
    lr --> tn
    tc --> co
    tn --> co
    md --> co
```

The first three jobs also use `traccar.normalise` directly; those arrows are left out to keep the picture readable.

### Modules most others depend on

A change here can affect almost everything, so run all the tests after touching one.

| Module | Imported by | Why it matters |
| --- | --- | --- |
| `models` | 20 modules | Every table |
| `db` | 16 | The session each route and job uses |
| `core.config` | 13 | Settings from `.env` |
| `traccar.normalise` | 13 | `NormPosition`, the one shape for a GPS reading |
| `api.deps` | 11 | Permissions and the audit log |
| `core.security` | 9 | Passwords, access tokens and the limits on wrong passwords |
| `traccar.client` | 9 | The only route to Traccar |

### Exact dependencies, module by module

Only imports within the app. *Italic* means imported inside a function, when it is needed.

| Module | Depends on |
| --- | --- |
| `main` | every `api` router, `alerts.runner`, `usage.runner`, `roads.runner`, `engine.runner`, `core.config`, `core.limits` |
| `init_db` | `db`, `models` |
| `db`, `core.security` | `core.config` |
| `core.sessions` | `core.config`, `core.security`, `models` |
| `core.two_step`, `core.password_reset` | `core.security`, `models` |
| `api.deps` | `core.security`, `db`, `models` |
| `api.routes` | `api.deps`, `api.engine`, `api.records`, `analytics.engine`, `core.*`, `db`, `invite_mail`, `models`, `places.lookup`, `roads.last_road`, `roads.lookup`, `roads.runner`, `traccar.*`, *`demo`* |
| `api.two_step` | `api.deps`, `api.routes`, `core.config`, `core.security`, `core.sessions`, `core.two_step`, `db`, `invite_mail`, `models` |
| `api.password_reset` | `api.deps`, `api.routes`, `core.password_reset`, `core.security`, `core.sessions`, `core.two_step`, `db`, `invite_mail`, `models` |
| `api.records` | `api.deps`, `core.text`, `db`, `models`, *`api.routes`*, *`alerts.tracker_sms`* |
| `api.trips` | `api.deps`, `api.records`, `core.text`, `db`, `models` |
| `api.zones` | `api.deps`, `api.records`, `core.text`, `db`, `models`, *`api.routes`*, *`alerts.tracker_sms`*, *`traccar.client`* |
| `api.alerts` | `api.deps`, `db`, `models` |
| `api.engine` | `api.deps`, `api.records`, `core.config`, `db`, `engine.rules`, `models`, `traccar.*` |
| `api.usage` | `api.deps`, `core.config`, `db`, `models`, `traccar.*`, `usage.runner`, `usage.saved`, `usage.tracks` |
| `api.team` | `api.deps`, `core.password_reset`, `core.security`, `core.sessions`, `db`, `invite_mail`, `models`, *`api.routes`*, *`api.password_reset`* |
| `api.platform` | `api.deps`, `api.engine`, `api.password_reset`, `api.records`, `api.team`, `core.security`, `core.sessions`, `core.text`, `core.two_step`, `db`, `invite_mail`, `models`, `traccar.client` |
| `alerts.runner` | `alerts.mailer`, `alerts.speeding`, `alerts.zone_runner`, `core.config`, `models`, `traccar.*`, *`db`* |
| `alerts.zone_runner` | `alerts.geofence`, `alerts.towns`, `core.config`, `models`, `places.lookup`, `roads.lookup`, `traccar.*` |
| `alerts.speeding`, `alerts.geofence` | `traccar.normalise` |
| `alerts.towns` | `alerts.geofence`, `traccar.normalise` |
| `alerts.mailer` | `core.config` |
| `invite_mail` | `alerts.mailer`, `core.config` |
| `usage.runner` | `models`, `traccar.*`, `usage.tracks`, *`db`* |
| `usage.tracks` | `analytics.engine`, `traccar.normalise` |
| `roads.runner` | `models`, `roads.last_road`, `roads.lookup`, `traccar.*`, `usage.runner`, *`db`* |
| `engine.runner` | `api.engine`, `api.records`, `engine.rules`, `models`, `traccar.*`, *`db`* |
| `roads.last_road` | `roads.lookup`, `traccar.normalise`, `usage.tracks` |
| `traccar.client` | `core.config` |
| `traccar.normalise` | `core.units` |
| `models`, `demo`, `roads.lookup`, `places.lookup`, `analytics.engine`, `alerts.tracker_sms`, `core.config`, `core.limits`, `core.text`, `core.units`, `usage.saved` | nothing in the app |

**One circular dependency to watch:** `api.routes` imports helpers from `api.records`, and `api.records` needs
`VehicleOut` from `api.routes`. It works only because `records` does that import inside its functions. Moving it to the
top of the file stops the backend from starting.

---

## 4. Backend: the important modules

### Core

| Module | What it does |
| --- | --- |
| [core/config.py](../backend/app/core/config.py) | `Settings`, read once from the environment or `.env` through `get_settings()`. Refuses to start in production with the default `SECRET_KEY` |
| [core/security.py](../backend/app/core/security.py) | Argon2 password hashing, signed access tokens, and limits on wrong passwords (kept in memory): 5 in 5 minutes for one account from one address, 30 in 5 minutes from one address, 20 in 15 minutes for one account from everywhere |
| [core/sessions.py](../backend/app/core/sessions.py) | Signed-in browsers: starting a session, renewing it, ending it when a copied token comes back or the password changes |
| [core/two_step.py](../backend/app/core/two_step.py) | Two-step sign-in for Intrafleet admins: authenticator-app codes, emailed codes and recovery codes, each usable once |
| [core/password_reset.py](../backend/app/core/password_reset.py) | One-time links for choosing a new password: 1 hour when asked for at sign-in, 4 hours from an admin |
| [core/limits.py](../backend/app/core/limits.py) | Refuses requests over 1 MB, and keeps sent values out of error answers |
| [core/text.py](../backend/app/core/text.py) | Shared input types such as `Registration`, `Money` and `OdometerKm`, with the largest values the database can hold |
| [core/units.py](../backend/app/core/units.py) | Traccar's knots and metres to km/h and km |

### Routes

Every path starts with `/api/v1`. With the backend running on your PC, http://localhost:8000/docs lists every route.

| File | Covers | Lowest role that can make changes |
| --- | --- | --- |
| [api/routes.py](../backend/app/api/routes.py) | `/auth/*`, `/fleet/live`, `/fleet/trails`, list, add and remove vehicles, add fuel | company admin (vehicles), fleet manager (fuel) |
| [api/two_step.py](../backend/app/api/two_step.py) | `/auth/two-step/*`: connecting an authenticator app or a new phone, and new recovery codes | Intrafleet admin |
| [api/password_reset.py](../backend/app/api/password_reset.py) | `/auth/forgot-password` and `/auth/reset-password`. The buttons for admins are in `api/team.py` and `api/platform.py` | no sign-in needed |
| [api/records.py](../backend/app/api/records.py) | Drivers, vehicle edits, speed limits, driver assignment, fuel log, maintenance, expenses | fleet manager; company admin for speed limits |
| [api/trips.py](../backend/app/api/trips.py) | Plan, start, finish and cancel trips | fleet manager |
| [api/zones.py](../backend/app/api/zones.py) | Zones, which vehicle has which, sending text-alert settings to a tracker | company admin |
| [api/alerts.py](../backend/app/api/alerts.py) | List, count, mark as seen | everyone in the client |
| [api/engine.py](../backend/app/api/engine.py) | Cut off a parked vehicle's engine and turn it back on. The rules are in [engine/rules.py](../backend/app/engine/rules.py), see [ENGINE-CUTOFF.md](ENGINE-CUTOFF.md) | fleet manager |
| [api/usage.py](../backend/app/api/usage.py) | Distance and speed over a period, and a day's path to replay | read only |
| [api/team.py](../backend/app/api/team.py) | Staff and invitations. Opening and accepting an invitation needs no sign-in | company admin |
| [api/platform.py](../backend/app/api/platform.py) | `/platform/*`: clients, trackers, Intrafleet admins, "View as client" | Intrafleet admin |

[api/deps.py](../backend/app/api/deps.py) is what they all share. `get_principal` turns the access token into a
`Principal` (user, client, role), and re-reads the role from the database on every request, so removing someone takes
effect at once. Routes ask for one of:

- `tenant()` or `tenant(Role.company_admin)`: signed in, with a client selected, and at least that role
- `platform_admin`: Intrafleet admins only

### Traccar

| Module | What it does |
| --- | --- |
| [traccar/client.py](../backend/app/traccar/client.py) | `TraccarClient`: devices, latest positions, history (`route`), create a device, send a command. Every failure becomes a `TraccarError` with no address or password in it |
| [traccar/normalise.py](../backend/app/traccar/normalise.py) | `normalise_position` turns raw JSON into a `NormPosition`. `classify_status` decides moving, idling, parked, offline, unknown or inactive |

A parked tracker still reports small speeds from GPS drift, so status isn't taken from speed alone: under 3 km/h is
still, 12 km/h and over is moving, and in between it depends on whether the vehicle covered 30 m in the last minute.
With the ignition off, only 25 km/h and over counts as moving.

### Alert rules

These are pure functions: the old state and new positions go in, the new state and what happened come out. That makes
them easy to test.

| Module | Rule |
| --- | --- |
| [alerts/speeding.py](../backend/app/alerts/speeding.py) | Starts at the 2nd reading in a row over the limit, ends at the first one at or below it. Nothing new within 5 minutes of the last one ending |
| [alerts/geofence.py](../backend/app/alerts/geofence.py) | A zone is a circle. Leaving or returning counts after 2 readings in a row |
| [alerts/towns.py](../backend/app/alerts/towns.py) | Towns entered while outside every zone. Not repeated until away for over an hour, or home in between |

### Distance, roads and places

| Module | What it does |
| --- | --- |
| [usage/tracks.py](../backend/app/usage/tracks.py) | Cleans positions, then works out `segments`, `totals` and `drives`. Traccar's own reports aren't used because they were wrong or timed out on a real tracker |
| [usage/saved.py](../backend/app/usage/saved.py) | Keeps replay answers for finished days in memory, so opening the same day again is quick |
| [roads/lookup.py](../backend/app/roads/lookup.py) | `RoadMap.match(lat, lon, course)`: the nearest road within 35 m, preferring one that runs the way the vehicle is heading |
| [roads/last_road.py](../backend/app/roads/last_road.py) | Follows a drive to find the last named road, for showing while parked |
| [places/lookup.py](../backend/app/places/lookup.py) | `town_at` (towns worth an alert) and `text` ("Zvimba district, 19 km from Norton") |

Roads and places are answered from two files shipped with the code, `roads.bin.gz` and `places.json.gz`, so looking
up a name sends no vehicle's location to anyone. They cover Zimbabwe only and are rebuilt by hand with
[build_roads.py](../backend/scripts/build_roads.py) and [build_places.py](../backend/scripts/build_places.py).

---

## 5. Background jobs

[main.py](../backend/app/main.py) starts four loops with the backend. None run when `DEMO_MODE=true` or
`ALERTS_ENABLED=false` (despite its name, that setting stops all four).

| Job | Every | Reads | Writes |
| --- | --- | --- | --- |
| [alerts/runner.py](../backend/app/alerts/runner.py), which also calls [zone_runner.py](../backend/app/alerts/zone_runner.py) | 30 s | New positions of vehicles with a speed limit or a zone | `alerts`, `speed_watch`, `zone_watch`, `town_watch`; sends emails |
| [usage/runner.py](../backend/app/usage/runner.py) | 2 min | Today's positions of every tracked vehicle, plus the last 7 days once an hour | `vehicle_days`, `usage_watch` |
| [roads/runner.py](../backend/app/roads/runner.py) | 1 min | Positions since the vehicle was last on a named road | `vehicle_roads` |
| [engine/runner.py](../backend/app/engine/runner.py) | 5 s | Engine commands the tracker hasn't answered, its replies, and for a cut-off its latest positions | `engine_commands`; sends the command again |

The first three work the same way:

1. Load the vehicles to check.
2. Read a saved bookmark (the `*_watch` tables, or `vehicle_roads`) to see how far the last pass got.
3. Ask Traccar for positions since then, and run them through the pure rules.
4. Save the result **and** the bookmark in one commit.
5. Only then send any email.

That order means a restart never repeats an alert. An error with one vehicle is logged and the loop moves on to the next.

The last 7 days are recalculated because a tracker that was out of coverage sends its stored positions late. A day is
always replaced, never added to, so nothing counts twice.

---

## 6. Database

All tables are in [models.py](../backend/app/models.py). Nearly every one belongs to a client through `organization_id`.

```mermaid
erDiagram
    organizations ||--o{ memberships : has
    users ||--o{ memberships : "role in"
    users ||--o{ refresh_tokens : "signed in with"
    users ||--o{ recovery_codes : "without the phone"
    users ||--o{ password_resets : "forgot password"
    users ||--o| email_codes : "code by email"
    organizations ||--o{ vehicles : owns
    organizations ||--o{ drivers : employs
    organizations ||--o{ zones : draws
    vehicles ||--o{ driver_assignments : history
    drivers ||--o{ driver_assignments : history
    vehicles ||--o{ vehicle_zones : "stays inside"
    zones ||--o{ vehicle_zones : for
    vehicles ||--o{ alerts : raises
    vehicles ||--o{ vehicle_days : "distance per day"
    vehicles ||--o| vehicle_roads : "last road"
    vehicles ||--o{ engine_commands : "cut off, back on"
    vehicles ||--o{ trips : makes
    vehicles ||--o{ fuel_transactions : logs
    vehicles ||--o{ maintenance_records : logs
    vehicles ||--o{ expenses : logs
```

| Group | Tables | Written by |
| --- | --- | --- |
| Accounts | `organizations`, `users`, `memberships`, `refresh_tokens`, `recovery_codes`, `email_codes`, `password_resets`, `invitations`, `platform_invitations` | `api.routes`, `api.two_step`, `api.password_reset`, `api.team`, `api.platform` |
| Fleet | `vehicles`, `drivers`, `driver_assignments`, `zones`, `vehicle_zones` | `api.records`, `api.zones`, `api.platform` |
| Engine cut-off | `engine_commands` | `api.engine` |
| Typed-in records | `trips`, `fuel_transactions`, `maintenance_records`, `expenses` | `api.trips`, `api.records`, `api.routes` |
| Worked out from GPS | `alerts`, `vehicle_days`, `vehicle_roads` | the background jobs (`api.alerts` marks alerts as seen) |
| Job bookmarks | `speed_watch`, `zone_watch`, `town_watch`, `usage_watch` | the background jobs. Routes clear some of them when a limit, zone or vehicle changes |
| History of changes | `audit_logs` | `audit()` in `api.deps` |
| Not used yet | `subscription_plans`, `subscriptions` | nothing |

Three columns that carry a lot of meaning:

- `vehicles.traccar_device_id` links a vehicle to its tracker. It is unique across all clients, so two can't hold the
  same tracker.
- `vehicles.tracker_assigned_at` is when the vehicle got that tracker. Anything the tracker recorded earlier belongs to
  whoever had it before, and must never be shown.
- `deleted_at` on vehicles, drivers, zones and organizations marks them as removed. The row stays, so old records still
  make sense.

**Changing the schema.** There is no migration tool. [init_db.py](../backend/app/init_db.py) runs on every start: it
creates missing tables by itself, but a new column on an existing table must also be added to its `COLUMNS` list. It
never changes or drops anything.

---

## 7. Frontend

Next.js with the App Router. Almost everything runs in the browser and reads from the backend with TanStack Query.

```mermaid
flowchart TD
    P["app/dashboard/*/page.tsx"] --> CO["components: ops, records, fleet, maps"]
    P --> H["Data hooks: lib/records, lib/usage, lib/ops/useOps"]
    P --> CA["Calculations: lib/ops/fleetRecords, lib/ops/trips"]
    CO --> H
    CA --> H
    H --> A[lib/api.ts]
    A -->|"/api/v1"| BE[Backend]
```

### Important modules

| Module | What it does |
| --- | --- |
| [lib/api.ts](../frontend/src/lib/api.ts) | `api()`, used for nearly every request. Adds the access token, renews it once on a 401, and turns errors into readable sentences. Also sign-in, sign-out and `viewAs` |
| [lib/records.ts](../frontend/src/lib/records.ts) | Types and hooks for typed-in records, such as `useVehicles` and `useTrips`. `useSave` writes, then refreshes everything that could have changed |
| [lib/ops/useOps.ts](../frontend/src/lib/ops/useOps.ts) | `useLiveFleet` and `useFleetTrails`: the 5-second poll, shared by every component |
| [lib/ops/fleetRecords.ts](../frontend/src/lib/ops/fleetRecords.ts) | Combines records into service status, licence checks, spending, KPIs and the needs-attention list |
| [lib/usage.ts](../frontend/src/lib/usage.ts) | Hooks for distance figures and replay |
| [components/ops/AppShell.tsx](../frontend/src/components/ops/AppShell.tsx) | Sidebar, search, theme, bell, and the "viewing as client" banner |
| [components/ops/sections.tsx](../frontend/src/components/ops/sections.tsx) | Which pages share a sidebar entry (Tracking, Fleet, Reports), their tabs and the breadcrumb |
| [components/ops/EarlyRequests.tsx](../frontend/src/components/ops/EarlyRequests.tsx) | Starts loading a page's data while "Loading your fleet…" is still showing |
| [components/FleetMap.tsx](../frontend/src/components/FleetMap.tsx), [ReplayMap.tsx](../frontend/src/components/ReplayMap.tsx) | The two MapLibre maps |
| [components/fleet.tsx](../frontend/src/components/fleet.tsx) | Vehicle list, the details panel, and its phone version |
| [components/ops/ui.tsx](../frontend/src/components/ops/ui.tsx), [charts.tsx](../frontend/src/components/ops/charts.tsx), [records/form.tsx](../frontend/src/components/records/form.tsx) | Shared building blocks: panels, tables, hand-drawn SVG charts, form fields |

### Pages and where their data comes from

| Page | Main data |
| --- | --- |
| `/dashboard` (Overview), `/dashboard/live` | `useLiveFleet`, `useFleetTrails`, `useFleetRecords` |
| `/dashboard/replay` | `useVehicles`, `useReplay` |
| `/dashboard/usage` (Distance & speed) | `useUsage` |
| `/dashboard/alerts` | `/alerts` |
| `/dashboard/drivers` | `useFleetRecords`, `useAssignments`, `useUsage`, `useLiveFleet` |
| `/dashboard/routes` | `useTrips` |
| `/dashboard/analytics` | `useTrips`, `useFleetRecords` |
| `/dashboard/maintenance` | `useFleetRecords` |
| `/dashboard/reports` | `useFleetRecords`, `useLiveFleet` |
| `/dashboard/fuel` | `useFleetRecords`. **Idle time is still sample data** from `demoOps.ts`, and is labelled so on the page |
| `/dashboard/records` | One tab per record type, in [components/records/](../frontend/src/components/records) |
| `/dashboard/team` | `/team` |
| `/two-step` | `/auth/two-step/*` |
| `/forgot-password`, `/reset-password/<token>` | `/auth/forgot-password`, `/auth/reset-password` |
| `/admin` | `/platform/*`, through [components/admin/](../frontend/src/components/admin) |
| `/` (landing page) | A simulated fleet in the browser, from `lib/demoFleet.ts`. No backend data |

[app/dashboard/layout.tsx](../frontend/src/app/dashboard/layout.tsx) guards every dashboard page: it restores the
session, then waits for the live fleet to load before showing anything. If Traccar is down when someone opens the
dashboard, every page shows an error, not just the map.

---

## 8. Main flows, step by step

### Signing in and staying signed in

1. `POST /auth/login` checks the password and returns an **access token** that lasts 15 minutes. It also sets a
   **refresh token** in a cookie that JavaScript can't read, which lasts 14 days.
2. `lib/api.ts` keeps the access token in memory only, so a page reload loses it.
3. On reload, or when a request gets a 401, `restoreSession()` trades the cookie for a new access token.
4. Each refresh token works once and is replaced every time. Browser tabs therefore take turns, using a browser lock.
   Two refreshing one after the other with the same token would sign one of them out.
5. A used token that comes back later was copied, so that whole session ends. Changing the password ends every other
   session of that person.

**Intrafleet admins need a second step.** After the right password, `/auth/login` answers "Two-step code required" and
the sign-in page asks for a code from their authenticator app, then sends all three together. Until an admin has
connected an app, `get_principal()` refuses everything except `/auth/me`, the password change and the set-up, and
`lib/api.ts` sends them to `/two-step`. Finishing the set-up ends their other sessions. An admin can't accept an
invitation to a client's team, because that would sign them in without the code.

**A code by email** replaces the app when an admin can't open it: `/auth/login/email-code` checks the password and sends
one. Reset links go to the same inbox, so a password chosen through a link sets `users.password_by_link`, and emailed
codes are refused until the app or a recovery code has been used once.

**Changing two-step sign-in** (`/two-step`, the shield button) always takes a code, so a stolen session isn't enough. A
code can come by email here too, after the password is typed again. Codes for signing in and for changes don't work for
each other. Connecting a phone emails the owner.

**A new password through a link.** Using a link sets the password, ends every session and cancels the person's other
links, but signs nobody in, so an Intrafleet admin still needs their code. `/auth/forgot-password` gives the same answer
for every email and looks the account up afterwards. Whoever holds a link can take over the account. So a company admin
who sends one only sees it when the account belongs to their client alone, and a link for an Intrafleet admin is only
ever emailed.

An Intrafleet admin using "View as client" gets an access token for that client. Anything they change is recorded under
their own name, marked `as_admin`.

### Showing the live map

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as Backend
    participant D as Database
    participant T as Traccar
    B->>A: GET /fleet/live (every 5 s)
    A->>D: this client's vehicles and tracker ids
    A->>T: devices and latest positions
    opt slow vehicles only
        A->>T: the last minute of positions
    end
    opt an engine command is waiting for its answer
        A->>T: the tracker's replies
    end
    A->>D: saved last roads
    A->>A: work out status, road and area
    A-->>B: one entry per tracked vehicle
```

Tracker ids always come from the database, never from the request. That is what stops one client from asking for another
client's vehicle.

### A car leaves Harare and reaches Norton

1. The tracker reports to Traccar as usual.
2. Within 30 seconds, `alerts.runner` runs `check_vehicle_zones` for that vehicle.
3. `geofence.evaluate_zone` sees 2 readings in a row outside the circle and returns an `exit`.
4. `places.lookup` and `roads.lookup` put the position into words. A `zone_exit` alert is saved, then emailed.
5. On later passes, `towns.evaluate_towns` returns Norton after 2 readings there. A `town_enter` alert is saved and
   emailed.
6. The website polls the alerts, so the bell, the pop-up and the Alerts page pick it up.

### Distance over a week or a month

`usage.runner` keeps one row per vehicle, day and driver in `vehicle_days`. `GET /usage` adds those rows up and never
asks Traccar, so a month loads as quickly as a day. Replay is the exception: it fetches that day's positions from Traccar.

---

## 9. Rules the code relies on

Breaking one of these causes a security hole or wrong figures, often without an error.

1. **Every query in a client route filters by `p.org_id`.** Use `_owned()` in `api.records` to load something by id. It
   returns 404, not 403, for another client's record, so nobody can find out that it exists.
2. **Never use positions from before `tracker_assigned_at`.** `tracked_since()` in `usage.runner` gives the earliest
   time allowed.
3. **Only Intrafleet admins link trackers.** Tracker ids are small numbers and easy to guess, so clients may not set
   them.
4. **Commit before sending email.** A crash while sending must not repeat an alert, and a link in an email must already
   work.
5. **In a job, take what you need for the log message first, and roll back before touching the vehicle again.** After a
   failed save, even reading `v.registration` raises an error, which would stop the pass for every other vehicle.
6. **Times are stored in UTC.** SQLite returns them without a time zone, so use the helpers (`utc`, `to_utc`, `_iso`). A
   "day" in the distance figures is a day in the client's own time zone.
7. **Unknown is `None`, never 0.** The screens show "Unavailable".
8. **Currencies are never added together.** Totals are kept per currency.
9. **Secrets live only in `.env`** and are used only by the backend.
10. **Keep the map credit.** Roads and towns come from OpenStreetMap, whose licence requires it.

---

## 10. Where to change what

| To do this | Change |
| --- | --- |
| Add a column to a table | `models.py`, **and** `COLUMNS` in `init_db.py` |
| Add a table | `models.py`. It is created on the next start |
| Add a group of routes | A new file in `api/`, then register its router in `main.py` |
| Add a field to a vehicle | `models.py`, `init_db.py`, `VehicleIn` and `VehicleOut` in `api/routes.py`, `VehiclePatch` in `api/records.py`, `VehicleRec` in `lib/records.ts`, `VehiclesTab.tsx` |
| Add a field to the live map | `fleet_live` in `api/routes.py` (and `demo.py`), `LiveVehicle` in `lib/api.ts`, `components/fleet.tsx` |
| Change when an alert fires | The rule in `alerts/speeding.py`, `geofence.py` or `towns.py` |
| Change what an alert says | `_describe` in `alerts/runner.py` or `alerts/zone_runner.py` for the email, `alertHeadline` in `lib/alerts.ts` for the screen |
| Add a kind of alert | A rule, a call to it from a runner, then `lib/alerts.ts`, `Notifications.tsx` and the Alerts page |
| Change what counts as moving | The constants at the top of `traccar/normalise.py`. This affects live status, distance **and** when an engine may be cut off |
| Change how distance is worked out | `usage/tracks.py`. Only the last 7 days or so are recalculated; older days keep their figures |
| Add a page | A folder in `app/dashboard/`, plus a tab in `SECTIONS` (`sections.tsx`), or `nav` in `AppShell.tsx` and `ALONE` in `sections.tsx` for its own sidebar entry |
| Update road or town names | `scripts/build_roads.py` or `scripts/build_places.py`, see [DEPLOY.md](DEPLOY.md#road-and-town-names) |
| Add a setting | `core/config.py` and `.env.example` |
| Add a client's towns as zones | `scripts/add_zim_towns.py` |
| Create the first admin on a new server | `scripts/make_admin.py` |

---

## 11. Outside libraries

**Backend** ([requirements.txt](../backend/requirements.txt), exact versions; [constraints.txt](../backend/constraints.txt) fixes what they bring along)

| Library | Used for |
| --- | --- |
| FastAPI, Uvicorn, Pydantic | Web server, routes, checking input |
| SQLAlchemy, psycopg | Database |
| httpx | Calls to Traccar |
| PyJWT, argon2-cffi | Access tokens, passwords |

**Frontend** ([package.json](../frontend/package.json))

| Library | Used for |
| --- | --- |
| Next.js, React, TypeScript, Tailwind | The website |
| TanStack Query | Fetching, caching and polling |
| MapLibre GL | Maps |
| qrcode.react | The square an authenticator app scans |
| lucide-react | The show-password icon only. The other icons are in `ops/icons.tsx` |

---

## 12. Tests

```powershell
cd backend
python -m pytest tests/unit          # rules and calculations, a few seconds
python -m pytest tests/integration   # routes, permissions and jobs
cd ../frontend
npm run typecheck
npm test                             # the security headers
```

The integration tests use a temporary SQLite database, while the live site uses Postgres, so check new column types
against both. [tests/conftest.py](../backend/tests/conftest.py) blanks the email password so tests can't send real
email. The frontend has type checking and a test of its security headers; the pages themselves have no automated tests.

| Changing | Look at |
| --- | --- |
| Permissions | `test_tenant_isolation.py`, `test_platform.py`, `test_team.py` |
| Sign-in and sessions | `test_sign_in_limits.py`, `test_sign_in_timing.py`, `test_sessions.py`, `test_tokens.py`, `test_throttle.py` |
| Password links | `test_password_reset.py`, `test_invite_mail.py` |
| Two-step sign-in | `test_two_step.py`, `test_email_code.py`, `test_two_step_changes.py`, `test_authenticator_codes.py` |
| Request limits and start-up checks | `test_request_limits.py`, `test_production_settings.py` |
| Alerts | `test_speeding.py`, `test_geofence.py`, `test_towns.py`, `test_speed_runner.py`, `test_zone_runner.py` |
| Distance and replay | `test_tracks.py`, `test_usage.py` |
| Engine cut-off | `test_engine_rules.py`, `test_engine_cutoff.py`, `test_engine_resend.py` |
| Roads and places | `test_roads.py`, `test_last_road.py`, `test_places.py` |
| The schema | `test_init_db.py` |

---

## 13. Loose ends

Things that could mislead someone reading the code.

- **Most of `analytics/engine.py` is unused.** Only `average_speed_kmh` is called by the app. The driver score, fuel
  anomaly and other formulas are tested but not connected to anything, and `api/routes.py` imports the module without
  using it.
- **Unused Traccar code.** The client's `trips`, `stops` and `summary`, and `normalise_trip` and
  `normalise_stop`, aren't called by the app. A comment in the client mentions a `relay.py` that doesn't exist.
- **Unused columns.** `fuel_transactions.receipt_path` and `alerts.assigned_user_id` are never used.
  `alerts.dedupe_key` is written but never checked; the bookmark tables are what prevent repeats.
- **Shared helpers sit in route files.** `_owned`, `to_utc` and `add_vehicle` are in `api/records.py`, and `VehicleOut`
  is in `api/routes.py`. Moving them to a file of their own would remove the circular dependency in section 3.
- **Only one backend process is possible.** The jobs and the sign-in limit both live in its memory, so running a second
  copy needs a separate worker and a shared store first.
- **Two copies of the demo fleet.** `backend/app/demo.py` and `frontend/src/lib/demoFleet.ts` must be kept in step.
