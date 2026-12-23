# Speed alerts per vehicle, with email — design

Approved 2026-12-23 (in conversation).

## Why
A fleet owner should hear about speeding while it happens, without watching the live map. Each vehicle gets
its own limit; each client sets limits on its own vehicles and decides who hears about each one.

## Goals
- Per-vehicle speed limit in km/h (blank = no alerts) and a per-vehicle list of email addresses.
- Background check that runs whether or not anyone is signed in.
- One alert per speeding episode, shown in the app, and one email per episode to that vehicle's addresses.
- Emails sent from intrafleet4@gmail.com through Gmail SMTP with an app password.

## Non-goals (now)
SMS, geofences (the next alert kinds), per-road limits, push notifications, digest emails.

## Anti-goals
- An email per GPS reading: a long spell of speeding must give one email, not dozens.
- Alerts that leak across clients: a vehicle's alerts and settings belong to its organization only.
- The Gmail app password in the repo, in logs or in any API response.

## Approaches considered
1. **Traccar's built-in overspeed event** (set `speedLimit` on the device, poll `deviceOverspeed` events).
   Less code, but whether the event repeats during one long episode depends on Traccar settings that its docs
   leave unclear, and the device limit lives in two places.
2. **The app detects episodes itself from position history** (chosen). Every 30 s, for each vehicle with a
   limit, read the positions since the last check from Traccar's route report and run a small, fully tested
   episode rule. One source of truth for the limit; behaviour under our control.
3. Sampling only the latest position every 30 s: misses short bursts between checks. Rejected.

## Design
- **Settings** (`vehicles.speed_limit_kmh`, `vehicles.alert_emails`): edited on the Vehicles records tab.
  Company admins (and Intrafleet admins viewing as the client) edit; everyone in the client sees them.
  Emails: up to 10, validated, stored lower-case.
- **Episode rule**: a position counts as over when its speed is above the limit. An episode starts at the
  2nd consecutive over position (one stray reading is GPS noise) and ends at the first position at or below
  the limit. While it lasts, the alert's top speed is kept up to date. A new episode for the same vehicle
  within 5 minutes of the last one ending does not make a new alert (flapping around the limit).
- **State** (`speed_watch` table, one row per vehicle): last position time checked, current over-streak,
  open episode's alert id, when the last episode ended. Positions from before the vehicle got its tracker
  are ignored (same rule as the live map).
- **Alert** (existing `alerts` table): kind `speeding`, severity `warning`, description with registration,
  top speed, limit, local time (organization time zone) and address or coordinates; status open → seen.
  Added columns: `top_speed_kmh`, `limit_kmh`, `lat`, `lon`, `email_status` (`sent` / `not_configured` /
  `failed` / `no_recipients`).
- **Email**: sent once, when the episode starts, in a worker thread so the server never blocks. If the SMTP
  password isn't set the alert is still recorded (`not_configured`). Failures are logged without the password.
- **In the app**: an Alerts page (newest first, filter open/all, "Mark seen"), with the number of open alerts
  on the sidebar link. Anyone in the client can view and mark seen.
- **Runner**: an asyncio task started with the backend (skipped in demo mode and when `ALERTS_ENABLED=false`,
  which tests use). One backend process runs it; the production image already runs a single uvicorn worker.

## Left to the builder
Exact layout of the settings form and Alerts page (following the existing records/ops styles), email wording.
