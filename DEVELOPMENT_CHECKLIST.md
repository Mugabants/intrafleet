# Development checklist (status as of 2026-12-24)

What works, what has been checked and what is missing. For how it works, see [docs/CODE-ROADMAP.md](docs/CODE-ROADMAP.md).

Legend: ✅ working · 🟡 partly done, or not fully checked · ⬜ not started

## Tests

- ✅ Backend: 310 tests pass (rules and calculations, routes, permissions, background jobs). Run them with
  `python -m pytest tests` in `backend`
- ✅ Frontend: type checking passes (`npm run typecheck`), and the security headers are tested (`npm test`)
- ⬜ Frontend: no automated component or browser tests

## Working

**Platform**
- ✅ Live on one server with Docker Compose, HTTPS through Caddy, and daily database backups that are also copied to a PC
- ✅ A real Teltonika FMC920 reports through Traccar to the live map
- ✅ Sign-in with rotating refresh tokens, a limit on failed attempts, and a forced change of temporary passwords
- ✅ "Forgot password?" on the sign-in page, and password links sent by a company admin or an Intrafleet admin
- ✅ Two-step sign-in for Intrafleet admins: authenticator app, a code by email, recovery codes, and a reset by another admin
- ✅ Intrafleet admins change their phone or get new recovery codes inside the app
- ✅ Sidebar with six entries; related pages are tabs
- ✅ Separate client accounts, three staff roles and an audit log
- ✅ Admin area: clients, trackers, Intrafleet admins and "View as client"
- ✅ Team page: one-time invitation links, emailed and shown to copy

**Tracking**
- ✅ Live map with trails, follow mode, filter and search; road and area names for Zimbabwe; last road while parked
- ✅ Replay of recorded drives
- ✅ Distance, driving time, top and average speed per vehicle and driver, over any period
- ✅ Alerts for speeding, leaving or returning to a zone, and towns entered while outside every zone: Alerts page, bell,
  pop-up and email

**Records**
- ✅ Vehicles, zones, drivers and their assignment history, fuel, maintenance, expenses
- ✅ Trips: plan, start, arrive, cancel, or log past ones
- ✅ Overview, Routes, Drivers, Maintenance, Reports (CSV and print) and Analytics, worked out from these records
- ✅ Light and dark theme, phone layout

## Partly done

- 🟡 Fuel page: refuels and efficiency are real, but idle time is still sample data, labelled as such
- 🟡 Town alerts: tested on a copy of the app; none has been seen on the live site yet
- 🟡 FMC150 and FMC650 trackers: the setup is documented but not tried with a real one

## Written but not connected

- 🟡 Driver score, fuel anomaly, utilisation and route adherence formulas (`backend/app/analytics/engine.py`): tested,
  but no page uses them
- 🟡 Tables for plans and subscriptions, and columns for receipt files and assigning alerts: nothing uses them

## Not started

- ⬜ Real idle time and harsh-driving events from trackers
- ⬜ Push updates instead of polling
- ⬜ A separate worker, needed before running more than one backend process
- ⬜ A database migration tool. `app.init_db` adds tables and columns, but can't change or remove them
- ⬜ Two-step sign-in for client users (Intrafleet admins have it), receipt uploads, plans and billing
- ⬜ Switching between clients for someone who belongs to more than one (sign-in opens the first)
- ⬜ XLSX and PDF reports

## To check

1. The `/api/socket` path and message shape against the installed Traccar, before building push updates.
2. The unit of `engineHours`, before showing it.
3. Library versions are exact: `requirements.txt` and `constraints.txt` for the backend, `package-lock.json` for the
   frontend. They only get security fixes when someone updates them, so check them every month or so.
