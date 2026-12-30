# Intrafleet

Multi-tenant fleet management built on top of [Traccar](https://www.traccar.org/). Intrafleet adds client accounts, users and roles, a live map, alerts, trip and cost records, and an operations dashboard over a Traccar GPS server, so several companies can share one deployment without seeing each other's vehicles.

> **Status: live, with a real tracker reporting.** [DEVELOPMENT_CHECKLIST.md](DEVELOPMENT_CHECKLIST.md) lists what works, what is partly done and what is missing.

## Features

- **Live fleet map**: MapLibre map that polls the API and moves markers smoothly between GPS fixes. It also has trails, follow mode, a status filter and search. Clicking a vehicle shows its road and area, or the last road it drove on while it is parked (Zimbabwe only).
- **Engine cut-off**: fleet managers and admins can stop a parked vehicle from starting, through a relay on its tracker ([how it works](docs/ENGINE-CUTOFF.md)).
- **Distance & speed**: distance, max speed and average speed per vehicle and driver for today, 1 or 2 weeks, a month, all time or chosen dates. Worked out from the recorded positions (`backend/app/usage/`), a day at a time, and credited to whoever was assigned to the vehicle.
- **Replay**: opens on a vehicle's last drive and plays its recorded path on the map; any earlier day can be picked.
- **Alerts**: speeding, leaving or returning to a zone, and each town entered while outside every zone. Shown in the app and emailed.
- **Dashboard**: overview, live fleet, replay, distance & speed, alerts, drivers, routes, maintenance, fuel, reports and analytics pages.
- **Fleet records (data entry)**: admins and fleet managers add and edit vehicles and drivers, assign drivers to vehicles (with history), and log refuels, maintenance jobs and other expenses. Viewers get read-only access.
- **Trips**: dispatch plans trips, marks them started and arrived (with odometer and delivered/failed drops), or logs past ones. Routes and Analytics are worked out from these trips.
- **Team and invitations**: company admins invite staff by email address and role. The one-time link is emailed to them, and shown to copy as well. The invitee picks a password (or uses an existing account) and is signed straight in. Admins can change roles and remove people; removal ends access at once.
- **Multi-tenancy and RBAC**: every request is scoped to the caller's organisation. A request for another tenant's vehicle or device returns 404.
- **Auth**: Argon2 password hashing, short-lived access tokens, rotating refresh tokens and login throttling. Intrafleet admins also need a code from an authenticator app, or one sent by email. A forgotten password is replaced through a one-time link, asked for on the sign-in page or sent by an admin.
- **Analytics**: 12-week trends for on-time arrivals, delivery success, vehicles in use and cost per km, worked out from the trips and costs that were entered.
- **Honest data**: when inputs are missing, metrics show "Unavailable" instead of zero. Demo data is flagged and labelled in the UI, and so is the one panel still on sample data (idle time on the Fuel page).
- **Teltonika trackers**: Traccar listens on port 5027 (TCP/UDP). There is a script to register a tracker against an organisation.
- **Demo mode**: a simulated fleet, so you can try the app without hardware.

A page-by-page tour with screenshots is in [docs/WALKTHROUGH.md](docs/WALKTHROUGH.md).

## Tech stack

| Layer | Tech |
| --- | --- |
| Frontend | Next.js 15 (App Router), React 19, TypeScript, Tailwind, TanStack Query, MapLibre GL |
| Backend | FastAPI, SQLAlchemy 2, Pydantic 2, PyJWT, Argon2, httpx |
| Data | PostgreSQL 16 (SQLite for local dev) |
| GPS engine | Traccar 6 |
| Deployment | Docker Compose, Caddy (HTTPS) |

## Getting started (Windows PowerShell)

Prerequisites: Docker Desktop, Python 3.11+ and Node.js 20+.

```powershell
Copy-Item .env.example .env
# Edit .env and set SECRET_KEY and TRACCAR_DB_PASSWORD, e.g.:
#   python -c "import secrets; print(secrets.token_hex(32))"
docker compose up -d db traccar        # Postgres + Traccar (admin site on http://localhost:8082)
```

Backend:

```powershell
cd backend
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt   # the API and what its tests need
python -m pytest tests/unit            # pure logic, no database needed
python -m pytest tests/integration
python -m app.init_db                  # creates any missing tables (run again after pulling new tables)
uvicorn app.main:app --reload          # API docs at http://localhost:8000/docs
```

Frontend (in a new terminal):

```powershell
cd frontend
npm install
npm run dev                            # http://localhost:3000
```

### Demo fleet

To use simulated vehicles instead of real trackers, set `DEMO_MODE=true` in `backend/.env`, then run:

```powershell
python seed_demo.py
```

### Real trackers

See [docs/TRACKERS.md](docs/TRACKERS.md) for Teltonika setup, port forwarding and registering trackers.

### Clients and Intrafleet admins

Each client company has its own account and sees only its own vehicles, drivers and staff. The Intrafleet team
manages clients from the **Admin** area (`/admin`):

- **Clients**: create a client; its first user is emailed a one-time invite link (also shown to copy) and becomes the client's admin
  and invites their own staff from the Team page. "View as client" opens the app exactly as that client sees it,
  with a banner; changes made there are logged under the admin's name.
- **Trackers**: add a tracker by IMEI, assign it to a client (as a new vehicle or one they already have), move it
  or unassign it. A client never sees a tracker's history from before they got it. Clients can't link trackers
  themselves.
- **Admins**: invite other team members as Intrafleet admins, or remove them.

After updating the code, bring an existing database up to date, then make the first admin (once):

```powershell
cd backend
python -m app.init_db
python scripts\make_admin.py you@example.com
```

An Intrafleet admin can't also be a user in a client account: use a separate email for each.

The first time an admin signs in, they connect an authenticator app (Google Authenticator, Microsoft Authenticator or
similar) and save ten recovery codes. When they can't open the app, they can get a code by email. See [DEPLOY.md](docs/DEPLOY.md#an-admin-lost-their-phone) for a lost phone.

## Running everything in Docker

```powershell
docker compose up -d --build
```

This starts Postgres, Traccar, the API (`localhost:8000`) and the website (`localhost:3000`). For a production server with HTTPS, follow [docs/DEPLOY.md](docs/DEPLOY.md), or [docs/DEPLOY-AWS.md](docs/DEPLOY-AWS.md) for step-by-step on AWS Lightsail.

## Project layout

```
backend/
  app/
    api/          routes and tenant/RBAC dependencies
    alerts/       speed, zone and town alerts, and email
    usage/        distance and speed per day, drives to replay
    roads/        road names, and the last road driven
    places/       town and district names
    core/         config, security, unit conversion
    traccar/      Traccar REST client and data normalisation
    analytics/    formulas (only average speed is used so far)
  scripts/        run by hand: make an admin, add a tracker, rebuild the map data
  tests/          unit and integration tests
frontend/
  src/app/        landing, login, dashboard and admin pages
  src/components/ maps, charts, record forms and UI shell
  src/lib/        API client, data hooks, calculations, demo data
deploy/           production compose override, Caddyfile, Traccar DB init, backups
docs/             the guides listed under Documentation
```

## Configuration

All settings live in `.env`; see [.env.example](.env.example) for the full list. The important ones:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Signs JWTs. In production the app refuses to start without a real value. |
| `ENVIRONMENT` | `development` or `production` |
| `DEMO_MODE` | `true` for the simulated fleet, `false` for real trackers |
| `POSTGRES_PASSWORD`, `TRACCAR_DB_PASSWORD` | Database passwords |
| `TRACCAR_BASE_URL`, `TRACCAR_TOKEN` | Backend access to the Traccar API (server-side only) |
| `APP_DOMAIN` | Production domain used by Caddy |
| `REDIRECT_DOMAINS` | Optional: other addresses that send people to `APP_DOMAIN`, such as the bare domain, `www` or an old address |
| `NEXT_PUBLIC_MAP_STYLE` | Optional MapLibre style URL (default: Carto Dark Matter) |
| `SMTP_USER`, `SMTP_PASSWORD` | Gmail account and app password that send speed alert and invitation emails (see below) |

### Speed and zone alerts

Each vehicle can have a speed limit, zones it must stay inside, and up to 10 email addresses (Fleet → Vehicles →
Alerts; company admins only). Zones are circles (a centre point and a radius) made under Fleet → Zones. Two
readings in a row outside a zone raise a "Left <zone>" alert and email; two back inside raise "Back in <zone>". While the vehicle is outside all its
zones, each town it enters raises "Entered <town>".
Alerts show on the Alerts page, on the header bell, and as a pop-up while the app is open.

Speed: The backend checks the trackers every 30 seconds. Two readings in a row over the limit start a
spell of speeding: it shows under **Alerts** and each address gets one email. No new alert for the same
vehicle within 5 minutes of the last spell ending.

Emails go out from `SMTP_USER` (intrafleet4@gmail.com) through Gmail. Gmail needs an **app password** for this:
sign in to that Google account, turn on 2-Step Verification, then Security → App passwords → create one and
put the 16 characters after `SMTP_PASSWORD=` in `backend/.env` (and in the server's `.env`). Check it with:

```powershell
cd backend; .venv\Scripts\python -m app.alerts.mailer you@example.com
```

## Security

- Traccar credentials stay on the server; the browser only talks to the FastAPI backend.
- Tenant scoping is enforced in `backend/app/api/deps.py`. Unknown or foreign IDs return 404.
- Never commit `.env`. It is in `.gitignore`.

## Documentation

- [Code roadmap](docs/CODE-ROADMAP.md): how the code works, where the important modules are, what depends on what
- [Architecture](docs/ARCHITECTURE.md): components, tenancy model, verified Traccar units, data honesty rules
- [Walkthrough](docs/WALKTHROUGH.md): the screens, page by page
- [Deployment](docs/DEPLOY.md): single-server production setup, backups and updates
- [AWS](docs/DEPLOY-AWS.md): the same on AWS Lightsail, step by step
- [Trackers](docs/TRACKERS.md): connecting Teltonika devices
- [Development checklist](DEVELOPMENT_CHECKLIST.md): what's done, what's verified, what's next
