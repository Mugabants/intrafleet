# Speed Alerts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Per-vehicle speed limits that raise one in-app alert and one email per speeding episode.

**Architecture:** A pure episode rule (`app/alerts/speeding.py`) runs over Traccar route positions; a runner
(`app/alerts/runner.py`) polls every 30 s from a FastAPI lifespan task, stores state in `speed_watch`, writes
`alerts`, and sends mail through `app/alerts/mailer.py` (Gmail SMTP, in a worker thread). New routes in
`app/api/alerts.py`; the web app gets a settings section on the Vehicles records tab and an Alerts page.

**Tech Stack:** FastAPI, SQLAlchemy 2, httpx (Traccar), smtplib + email.message, Next.js 15, TanStack Query.

**Spec:** docs/superpowers/specs/2026-12-23-speed-alerts-design.md

## Global Constraints
- Episode starts at the 2nd consecutive position with speed > limit; ends at the first position with speed <= limit.
- No new alert for a vehicle within 5 minutes (`COOLDOWN = timedelta(minutes=5)`) of its last episode ending.
- Poll interval 30 s (`POLL_SECONDS = 30`). Runner off when `demo_mode` or `alerts_enabled=False`.
- Up to 10 alert emails per vehicle, stored lower-case; limit 10–250 km/h or null (off).
- Settings edited by company_admin (and super_admin as client); alerts visible to and markable by everyone in the org.
- SMTP password never logged, returned by an API, or committed. Defaults: host `smtp.gmail.com`, port 587, STARTTLS.
- Positions before `vehicle.tracker_assigned_at` are ignored.
- No Co-Authored-By lines in commits (user instruction).

## Review Focus
- Backend restart mid-episode: state comes from `speed_watch`, so no duplicate alert/email (test in Task 4).
- Traccar unreachable: the runner logs and retries next tick, never crashes the loop (test in Task 4).
- Limit changed or cleared mid-episode: clearing closes the episode, no further updates (test in Task 4).
- Vehicle in another org: alert routes 404, settings route 404 (test in Task 5 / Task 1).
- First check for a vehicle: start from now − 2 min, not from the beginning of history (test in Task 4).

---

### Task 1: Data model and speed-alert settings route

**Files:** Modify `backend/app/models.py`, `backend/app/init_db.py`, `backend/app/api/routes.py` (VehicleOut),
`backend/app/api/records.py`. Test: `backend/tests/integration/test_speed_alerts.py`.

**Interfaces — Produces:**
- `Vehicle.speed_limit_kmh: float | None`, `Vehicle.alert_emails: list[str]` (JSON, default `[]`).
- `Alert` new nullable columns: `top_speed_kmh`, `limit_kmh`, `lat`, `lon` (Float), `email_status` (String(20)), `started_at` (DateTime tz).
- `SpeedWatch(vehicle_id PK/FK, checked_until: datetime|None, over_streak: int=0, open_alert_id: uuid|None, last_ended_at: datetime|None)`, table `speed_watch`.
- `PUT /api/v1/vehicles/{id}/speed-alert` body `{"speed_limit_kmh": float|null, "alert_emails": [str]}` → VehicleOut; `VehicleOut` gains both fields.

- [ ] Step 1: tests `test_admin_sets_speed_alert` (200, emails lower-cased, round-trips in GET /vehicles),
  `test_manager_cannot_set_speed_alert` (fleet_manager → 403), `test_speed_alert_validation` (limit 5 → 422, 11 emails → 422, "not-an-email" → 422),
  `test_speed_alert_other_org_vehicle_404`; in `tests/unit/test_init_db.py` `test_upgrade_adds_speed_alert_columns`.
- [ ] Step 2: run, expect failures.
- [ ] Step 3: add columns (+ COLUMNS entries for vehicles.* and alerts.*; JSON column as `JSON` kind), model, route (`tenant(Role.company_admin)`, audit `vehicle_speed_alert`).
- [ ] Step 4: run Task 1 tests + full suite, expect pass. Step 5: commit.

### Task 2: Episode rule

**Files:** Create `backend/app/alerts/__init__.py`, `backend/app/alerts/speeding.py`. Test: `backend/tests/unit/test_speeding.py`.

**Interfaces — Produces:**
- `@dataclass WatchState(over_streak: int, open: bool, last_ended_at: datetime | None)`
- `@dataclass Episode(kind: Literal["start","update","end"], position: NormPosition, top_speed_kmh: float)`
- `evaluate(state: WatchState, positions: list[NormPosition], limit_kmh: float) -> tuple[WatchState, list[Episode]]`
  — positions sorted by fix_time; positions with speed None or fix_time None skipped; "start" emitted at 2nd consecutive over (only if
  outside COOLDOWN of `last_ended_at`, measured at that position's fix_time; inside cooldown the streak counts but no start); "update" when an open
  episode sees a new top speed; "end" at first <= limit position, setting `last_ended_at`.

- [ ] Step 1: tests — `test_single_spike_is_ignored`, `test_two_overs_start_episode`, `test_long_episode_one_start_updates_top_speed`,
  `test_episode_ends_at_or_below_limit` (speed == limit ends it), `test_cooldown_suppresses_new_episode`, `test_after_cooldown_new_episode`,
  `test_streak_carries_across_calls` (1 over in call 1, 1 over in call 2 → start in call 2).
- [ ] Steps 2–5: fail, implement, pass, commit.

### Task 3: Mailer

**Files:** Create `backend/app/alerts/mailer.py`; modify `backend/app/core/config.py`, `backend/.env.example` (if present). Test: `backend/tests/unit/test_mailer.py`.

**Interfaces — Produces:**
- Settings: `alerts_enabled: bool = True`, `smtp_host = "smtp.gmail.com"`, `smtp_port = 587`, `smtp_user = ""`, `smtp_password = ""`, `mail_from = ""` (defaults to smtp_user), `app_url = "http://localhost:3000"`.
- `def send_email(to: list[str], subject: str, body: str, smtp_factory=smtplib.SMTP) -> str` returning `"sent" | "not_configured" | "no_recipients" | "failed"`.
- `async def send_email_async(...) -> str` via `asyncio.to_thread`.

- [ ] Step 1: tests with a fake SMTP class: `test_not_configured_without_password`, `test_no_recipients`, `test_sends_with_starttls_and_login`
  (asserts starttls called, login(user, password), message To/From/Subject), `test_failure_returns_failed_and_hides_password` (raise SMTPAuthenticationError; caplog has no password).
- [ ] Steps 2–5.

### Task 4: Runner

**Files:** Create `backend/app/alerts/runner.py`; modify `backend/app/main.py` (lifespan). Test: `backend/tests/integration/test_speed_runner.py`.

**Interfaces — Consumes:** Task 1 models, Task 2 `evaluate`, Task 3 `send_email_async`, `TraccarClient.route`, `normalise_position`.
**Produces:** `async def check_once(db: Session, client: TraccarClient, now: datetime, send=send_email_async) -> int` (alerts created);
`async def run_forever()`; lifespan starts it unless demo_mode / not alerts_enabled.

Behaviour: for each non-deleted vehicle with a tracker and a limit: window from `max(watch.checked_until or now−2min, tracker_assigned_at)` to now;
apply `evaluate`; "start" → Alert(kind "speeding", severity "warning", status "open", dedupe_key f"speeding:{vehicle_id}:{fix_time iso}", fields) and
email to `vehicle.alert_emails` with subject `"Speeding: {registration} at {top} km/h"` and a body giving name, speeds, limit, local time in org tz,
address or "lat, lon", and `{app_url}/dashboard/alerts`; "update" → raise top_speed_kmh/description; "end" → clear open_alert_id. Vehicle with limit
cleared while open → close the episode. `checked_until` = last position time seen (or now if none). Traccar error → log, keep state, return.

- [ ] Step 1: tests with an httpx MockTransport Traccar: `test_episode_creates_one_alert_and_one_email`, `test_restart_mid_episode_no_duplicate`
  (two check_once calls over a continuing episode → 1 alert, 1 email, top speed updated), `test_traccar_down_keeps_state`,
  `test_first_check_starts_two_minutes_back`, `test_cleared_limit_closes_episode`, `test_email_status_recorded` (not_configured when no password).
- [ ] Steps 2–5.

### Task 5: Alerts API

**Files:** Create `backend/app/api/alerts.py`; modify `backend/app/main.py`. Test: add to `backend/tests/integration/test_speed_alerts.py`.

**Produces:** `GET /api/v1/alerts?status=open|all&limit=50` → list of `{id, vehicle_id, registration, kind, severity, description, status,
top_speed_kmh, limit_kmh, lat, lon, email_status, started_at, created_at}` newest first; `GET /api/v1/alerts/count` → `{"open": int}`;
`POST /api/v1/alerts/{id}/seen` → 204 (status "acknowledged").

- [ ] Step 1: tests `test_list_alerts_newest_first`, `test_viewer_can_mark_seen`, `test_alert_from_other_org_404`, `test_count_open`.
- [ ] Steps 2–5.

### Task 6: Web app

**Files:** Modify `frontend/src/components/records/VehiclesTab.tsx`, `frontend/src/components/ops/AppShell.tsx`, `frontend/src/lib/api.ts`;
create `frontend/src/app/dashboard/alerts/page.tsx`.

- Speed alert section on each vehicle (limit km/h, emails one per line or comma-separated), editable by company_admin/super_admin, read-only otherwise.
- Alerts page: Open / All toggle, rows with time (local), vehicle, top speed vs limit, place, email status, "Mark seen".
- Sidebar "Alerts" item with `badge` = open count (coral), refetched every 30 s.
- [ ] `npx tsc --noEmit` and `npm run build` pass; check in the browser with a seeded alert. Commit.

### Task 7: Email setup and end-to-end check

- Add `SMTP_USER=intrafleet4@gmail.com`, empty `SMTP_PASSWORD=` to `backend/.env` (user fills the app password), document in README and DEPLOY-AWS
  (env vars for production `.env`), add to `deploy/aws/ec2-create.sh` template.
- With the user's password in place: send one test email (`python -m app.alerts.mailer you@example.com`), and set a low limit on Test car 1 to see a real alert.
