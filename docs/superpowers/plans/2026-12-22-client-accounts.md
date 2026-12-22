# Client Accounts and Intrafleet Admins Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give Intrafleet admins an Admin area to create client accounts, add and assign trackers, view the app as any client, and manage other admins, while clients keep seeing only their own vehicles.

**Architecture:** Clients stay `Organization` rows, scoped by `tenant()`. An Intrafleet admin is a `User` with `is_super_admin`; their access token may carry an `org` claim, meaning "viewing as that client", which `get_principal` honours. New `/platform/*` routes (admin only) live in `backend/app/api/platform.py`. Tracker history for a vehicle starts at a new `Vehicle.tracker_assigned_at`. The frontend gets an Admin page and a "viewing as" banner.

**Tech Stack:** FastAPI, SQLAlchemy 2, SQLite (dev) / Postgres, pytest + TestClient; Next.js 15, React 19, TanStack Query, Tailwind (`ops-*` colours).

**Spec:** `docs/superpowers/specs/2026-12-22-client-accounts-design.md`

## Global Constraints

- Admin routes and pages refuse everyone except users with `is_super_admin` (client admins, fleet managers, viewers and signed-out users all get 403/401).
- A client never sees another client's vehicles, positions, trails, users, or a tracker's history from before `tracker_assigned_at`.
- Client routes never set or change `traccar_device_id`; only `/platform` routes do.
- Every action by an admin viewing as a client is audit-logged with the admin's user id and `detail["as_admin"] = True`. Never put tokens or emails in audit `detail`.
- An admin can't remove themselves; the last admin can't be removed.
- An admin invite to an email that already has a client membership is refused (409).
- The demo organization (`is_demo`) can't receive trackers.
- No migration tool: new tables come from `create_all`; new columns on existing tables are added by `upgrade()` in `app/init_db.py`, which must be safe to run repeatedly on the real `dev.db`.
- Commits must not include a Co-Authored-By line.
- Backend tests run with `DEMO_MODE=false .venv/Scripts/python -m pytest -q` from `backend/`; frontend checks with `npx tsc --noEmit` and `npm run build` from `frontend/`.

## Review Focus

1. An admin viewing a client reloads the page: they must still be viewing the same client, not bounced to the Admin area with an error or into another client. (Task 2 test `test_refresh_keeps_viewed_client`.)
2. A tracker moved to a new client that hasn't reported since: the new client must see the vehicle with no position, not the old client's last position. (Task 5 test `test_live_hides_position_from_before_assignment`.)
3. Two admins assign the same tracker at once, or one assigns a tracker already on a vehicle: the second gets 409, never two vehicles on one tracker. (Task 4 test `test_assign_taken_tracker_conflicts`.)
4. A new client whose name matches an existing slug ("Intrafleet Tech" again): it gets a unique slug, not a 500. (Task 3 test `test_client_slug_is_unique`.)
5. An admin invite is accepted by someone who joined a client after the invite was sent: refused at acceptance, not only at creation. (Task 6 test `test_admin_invite_refused_at_accept_for_client_user`.)

---

### Task 1: Database changes and the first admin

**Files:**
- Modify: `backend/app/models.py`
- Modify: `backend/app/init_db.py`
- Create: `backend/scripts/make_admin.py`
- Test: `backend/tests/unit/test_init_db.py`

**Interfaces:**
- Produces: `Vehicle.tracker_assigned_at: Mapped[datetime | None]` (nullable, timezone-aware); model `PlatformInvitation` (table `platform_invitations`: `id`, `email`, `full_name`, `token_hash` unique, `invited_by` FK users, `expires_at`, `accepted_at`, `revoked_at`, timestamps); `upgrade(engine) -> list[str]` in `app/init_db.py` returning the names of columns it added; `main()` calls `create_all` then `upgrade`.
- `scripts/make_admin.py <email>`: sets `is_super_admin = True` for an existing user, prints "<email> is now an Intrafleet admin", exits 1 with a message if the user doesn't exist. Runs `upgrade()` first.

- [ ] **Step 1: Write the failing tests**

```python
def test_upgrade_adds_tracker_assigned_at_once(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path/'old.db'}")
    with eng.begin() as c:  # a vehicles table from before this change
        c.exec_driver_sql("CREATE TABLE vehicles (id CHAR(32) PRIMARY KEY, registration VARCHAR(32))")
    assert upgrade(eng) == ["vehicles.tracker_assigned_at"]
    assert upgrade(eng) == []
    assert "tracker_assigned_at" in {c["name"] for c in inspect(eng).get_columns("vehicles")}

def test_make_admin_sets_flag(tmp_path, monkeypatch): ...  # user exists -> flag True, exit 0; unknown email -> exit 1
```

- [ ] **Step 2: Run and confirm they fail** — `pytest tests/unit/test_init_db.py -v`, expected ImportError for `upgrade`.
- [ ] **Step 3: Implement** the model changes, `upgrade()` (inspect columns, `ALTER TABLE vehicles ADD COLUMN tracker_assigned_at DATETIME` only if missing; skip if the table doesn't exist), and the script (argument parsing like `scripts/reset_password.py`).
- [ ] **Step 4: Run the tests and the full suite** — all pass.
- [ ] **Step 5: Commit** — `git commit -m "Add tracker start time, admin invitations table and make_admin script"`

### Task 2: Admin sessions and viewing as a client

**Files:**
- Modify: `backend/app/api/deps.py`, `backend/app/api/routes.py` (login, refresh, `/auth/me`)
- Create: `backend/app/api/platform.py` (router, registered in `app/main.py` with prefix `/api/v1`)
- Test: `backend/tests/integration/test_platform.py` (fixture like `test_team.py`'s `env`, plus a super admin user `ops@intrafleet.io`)

**Interfaces:**
- `Principal` gains `as_admin: bool = False` (True when a super admin has an org selected).
- `get_principal`: super admin with `org` claim → `Principal(user.id, org_id, Role.super_admin, as_admin=True)` if that org exists and isn't deleted (else 403); without the claim → `Principal(user.id, None, Role.super_admin)`.
- `platform_admin()` dependency in `deps.py`: requires `p.role == Role.super_admin`, else 403 "Intrafleet admins only".
- `audit()` adds `"as_admin": True` to `detail` when `p.as_admin`.
- `POST /platform/view` body `{"organization_id": UUID | null}` → `TokenOut` with `access_token` for that org (or none). Reuses the caller's refresh cookie; returns `refresh_token: ""`.
- `POST /auth/refresh` accepts optional body `organization_id`: for a super admin, the new access token carries it if the org exists; for others it selects that membership if they have it, else their first membership (today's behaviour).
- `GET /auth/me` uses `get_principal` (not `tenant()`) and adds `is_platform_admin: bool` and `viewing_client: {"id": str, "name": str} | null`; `organization`/`currency`/`is_demo` describe the viewed client or are null.

- [ ] **Step 1: Write the failing tests** in `test_platform.py`:
  - `test_admin_without_client_is_refused_by_client_routes`: `GET /vehicles` → 403.
  - `test_view_as_client_sees_only_that_client`: admin views org A → `GET /vehicles` lists only A's vehicle; views B → only B's.
  - `test_refresh_keeps_viewed_client`: after `/platform/view` to A, `POST /auth/refresh` with `{"organization_id": A}` returns a token whose `/auth/me` has `viewing_client.id == A`.
  - `test_client_admin_cannot_use_platform_view`: company admin → 403.
  - `test_actions_while_viewing_are_audited_as_admin`: admin viewing A creates a driver → its `AuditLog` row has `user_id == admin` and `detail["as_admin"] is True`.
  - `test_me_for_admin`: no client → `is_platform_admin True`, `viewing_client None`, status 200.
- [ ] **Step 2: Run and confirm they fail.**
- [ ] **Step 3: Implement** the interfaces above. `tenant()` needs no change once `get_principal` sets `org_id`.
- [ ] **Step 4: Run `test_platform.py` and the full suite** — existing tests must still pass (they rely on `refresh` picking the first membership).
- [ ] **Step 5: Commit** — `git commit -m "Let Intrafleet admins view the app as a client"`

### Task 3: Clients list and creating a client

**Files:**
- Modify: `backend/app/api/platform.py`
- Test: `backend/tests/integration/test_platform.py`

**Interfaces:**
- `GET /platform/clients` → `[{"id", "name", "slug", "is_demo", "vehicles": int (active, not deleted), "users": int, "created_at"}]`, sorted by name, excluding deleted orgs.
- `POST /platform/clients` body `{"name": str 1–160, "admin_email": EmailStr, "admin_name": str | None}` → 201 `{"id", "name", "slug", "invite": {"token", "expires_at"}}`. Creates the org (slug from `slugify(name)` in `scripts/add_tracker.py`, moved to `app/core/text.py`; add `-2`, `-3`… on clash) and an `Invitation` with role `company_admin` for 7 days (`INVITE_DAYS` from `team.py`). Audited `client_create` without email.

- [ ] **Step 1: Write the failing tests:** `test_clients_list_counts` (A with 1 vehicle and 2 users → `vehicles 1, users 2`), `test_create_client_returns_working_invite` (accept the returned token via `/invitations/{token}/accept` → new user is `company_admin` of the new org and sees no vehicles), `test_client_slug_is_unique` (two clients named "Org A" → both 201, with different slugs), `test_platform_clients_refused_for_client_roles` (company admin, fleet manager, viewer → 403; no token → 401).
- [ ] **Step 2: Run and confirm they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run tests** — pass.
- [ ] **Step 5: Commit** — `git commit -m "Add client list and client creation for Intrafleet admins"`

### Task 4: Trackers: add, list, assign, move

**Files:**
- Modify: `backend/app/traccar/client.py`, `backend/app/api/platform.py`
- Test: `backend/tests/integration/test_platform.py` (monkeypatch `TraccarClient` methods as in `test_trails_only_cover_own_vehicles`)

**Interfaces:**
- `TraccarClient.find_device(imei: str) -> dict | None` (GET `/devices?uniqueId=`) and `TraccarClient.create_device(imei: str, name: str, model: str | None) -> dict` (POST `/devices`); add a private `_send(method, path, json)` with the same error handling as `_get`.
- `GET /platform/trackers` → `[{"device_id", "imei", "name", "model", "last_update", "status", "client": {"id","name"} | null, "vehicle": {"id","registration"} | null}]`; a device counts as assigned only if a non-deleted vehicle has it.
- `POST /platform/trackers` body `{"imei": 15 digits, "model": str | None, "name": str | None}` → 201 tracker row; returns the existing device (200) if the IMEI is already in Traccar.
- `POST /platform/trackers/{device_id}/assign` body `{"organization_id": UUID, "vehicle_id": UUID | None, "registration": str | None, "name": str | None}`: exactly one of `vehicle_id` or `registration` (422 otherwise). Refuses demo orgs (409 "Demo accounts can't get real trackers"), deleted orgs (404), a vehicle not in that org (404). Frees the device from any current vehicle (sets its `traccar_device_id = None`, keeps the vehicle active), then sets it on the target vehicle with `tracker_assigned_at = now`. A target vehicle that already has a different tracker → 409. Audited `tracker_assign`.
- `POST /platform/trackers/{device_id}/unassign` → frees it from its vehicle. Audited `tracker_unassign`.

- [ ] **Step 1: Write the failing tests:** `test_add_tracker_creates_device_once`, `test_assign_creates_vehicle_in_client`, `test_assign_to_existing_vehicle`, `test_move_keeps_old_vehicle_without_tracker` (old vehicle still listed for A with `traccar_device_id None`; B's vehicle has it and a `tracker_assigned_at`), `test_assign_taken_tracker_conflicts` (target vehicle already holds another tracker → 409), `test_assign_refuses_demo_org`, `test_trackers_routes_refused_for_client_roles`.
- [ ] **Step 2: Run and confirm they fail.**
- [ ] **Step 3: Implement.** Do the free-then-set in one transaction; rely on the unique `traccar_device_id` constraint and turn an `IntegrityError` into 409.
- [ ] **Step 4: Run tests** — pass.
- [ ] **Step 5: Commit** — `git commit -m "Let Intrafleet admins add trackers and assign them to clients"`

### Task 5: Lock tracker linking for clients, free trackers on deactivation, clamp history

**Files:**
- Modify: `backend/app/api/routes.py` (`create_vehicle`, `deactivate_vehicle`, `fleet_live`, `_recent_travel`, `fleet_trails`), `backend/app/api/records.py` (`update_vehicle`)
- Modify: `frontend/src/components/records/VehiclesTab.tsx`
- Test: `backend/tests/integration/test_tenant_isolation.py`, `backend/tests/integration/test_records.py`

**Interfaces:**
- `POST /vehicles` and `PATCH /vehicles/{id}` with `traccar_device_id` present → 403 "Only Intrafleet admins can link trackers" for every client role (super admins viewing as a client included: they use the Trackers page). `VehicleOut` still returns `traccar_device_id`.
- `DELETE /vehicles/{id}` also sets `traccar_device_id = None` and records `detail["freed_device"] = <id>` in the audit row.
- `fleet_live`: a position whose `fix_time < vehicle.tracker_assigned_at` is treated as no position (status from device only, lat/lon null).
- `fleet_trails` and `_recent_travel`: history start is `max(requested start, tracker_assigned_at)` per vehicle; a vehicle with `tracker_assigned_at None` is unlimited.
- `VehiclesTab.tsx`: the tracker field is shown read-only (text "Tracker 866… — set by Intrafleet") and never sent.

- [ ] **Step 1: Update and add failing tests:** change `test_device_cannot_be_claimed_twice_across_tenants` to expect 403 for both; add `test_client_cannot_set_tracker_on_update`, `test_deactivate_frees_tracker` (device then listed unassigned by `GET /platform/trackers`), `test_live_hides_position_from_before_assignment`, `test_trails_start_at_assignment` (route monkeypatch returns points before and after; only after are returned). Check `test_trails_only_cover_own_vehicles` still passes after creating its vehicle through the platform assign route.
- [ ] **Step 2: Run and confirm they fail.**
- [ ] **Step 3: Implement backend, then the form change.**
- [ ] **Step 4: Run the full suite and `npx tsc --noEmit`** — pass.
- [ ] **Step 5: Commit** — `git commit -m "Keep tracker linking with Intrafleet admins and start history at assignment"`

### Task 6: Intrafleet admins list and admin invitations

**Files:**
- Modify: `backend/app/api/platform.py`, `backend/app/api/team.py` (`view_invite`, `accept_invite`)
- Test: `backend/tests/integration/test_platform.py`

**Interfaces:**
- `GET /platform/admins` → `{"admins": [{"user_id","email","full_name","is_you"}], "invitations": [{"id","email","expires_at","expired"}]}`.
- `POST /platform/admins/invitations` body `{"email", "full_name": str | None}` → 201 `{"id","email","expires_at","token"}`. 409 "This person already uses a client account" if the email's user has any membership; 409 if already an admin. Replaces any live invite for that email.
- `DELETE /platform/admins/invitations/{id}` → 204.
- `DELETE /platform/admins/{user_id}` → 204, clears `is_super_admin` and revokes that user's refresh tokens; 409 for yourself or the last admin.
- `/invitations/{token}` and `/invitations/{token}/accept` also look up `PlatformInvitation` when no `Invitation` matches. View returns `organization: "Intrafleet (admin)"`, `role: "intrafleet_admin"`. Accept creates the user or checks the password exactly as now, refuses with 409 if the user has any membership, sets `is_super_admin`, and returns a token with no org.

- [ ] **Step 1: Write the failing tests:** `test_invite_admin_and_accept`, `test_admin_invite_refused_for_client_user`, `test_admin_invite_refused_at_accept_for_client_user`, `test_cannot_remove_self_or_last_admin`, `test_removed_admin_loses_access` (old access token → `/platform/clients` 403), `test_client_admin_cannot_invite_admin` (company admin → `POST /platform/admins/invitations` 403, and `POST /team/invitations` with role `super_admin` → 422).
- [ ] **Step 2: Run and confirm they fail.**
- [ ] **Step 3: Implement.** `get_principal` already re-reads `is_super_admin` on every request, so removal takes effect at once.
- [ ] **Step 4: Run the full suite** — pass.
- [ ] **Step 5: Commit** — `git commit -m "Add Intrafleet admin management and admin invitations"`

### Task 7: Admin area in the web app

**Files:**
- Modify: `frontend/src/lib/api.ts` (`Me` type, `viewAs`, `restoreSession`), `frontend/src/components/ops/AppShell.tsx` (nav, banner), `frontend/src/app/login/page.tsx` (redirect)
- Create: `frontend/src/app/dashboard/admin/page.tsx` (tabs Clients / Trackers / Admins), `frontend/src/components/admin/ClientsTab.tsx`, `TrackersTab.tsx`, `AdminsTab.tsx`

**Interfaces:**
- `Me` adds `is_platform_admin: boolean; viewing_client: { id: string; name: string } | null`.
- `viewAs(orgId: string | null): Promise<void>` posts `/platform/view`, stores the access token, keeps `orgId` in `sessionStorage["viewing_client"]`, clears the TanStack Query cache, and navigates to `/dashboard` (or `/dashboard/admin` for null). `restoreSession()` sends `{"organization_id": sessionStorage value}` when present.
- After login, `is_platform_admin && !viewing_client` → `/dashboard/admin`.
- Sidebar: admins not viewing a client see only "Admin"; while viewing, the normal client nav plus a banner on every page: "You're viewing {name} as an Intrafleet admin." with a "Back to Admin" button (`viewAs(null)`).
- Clients tab: table (Name with a "Demo" label when `is_demo`, Vehicles, Users, Created, "View as client"), "New client" form (company name, first user's name and email) showing the invite link once with a copy button, like the Team page.
- Trackers tab: table (IMEI, Model, Last report, Client / Unassigned, Assign or Move), "Add tracker" form (IMEI, model), Assign/Move dialog: pick client (demo hidden), then "New vehicle" (registration, name) or "Existing vehicle" (from `GET /platform/clients/{id}/vehicles`, added to `platform.py` in this task: `[{"id","registration","name","traccar_device_id"}]`, active vehicles only), plus "Unassign".
- Admins tab: list with "Remove" (hidden for yourself), "Invite admin" form showing the link once.

- [ ] **Step 1: Add the backend `GET /platform/clients/{id}/vehicles` test** (`test_client_vehicles_for_admin_only`) and route; run it.
- [ ] **Step 2: Build the pages and shell changes.**
- [ ] **Step 3: Run `npx tsc --noEmit` and `npm run build`** — no errors.
- [ ] **Step 4: Check in the browser** against the running dev servers with a local admin token: Admin area loads; create a test client; view as Intrafleet Tech shows Test car 1 and the banner; reload keeps the view; Back to Admin works; a client admin sees no Admin item and gets 403 on `/dashboard/admin` data. Remove the test client's data afterwards only if the owner agrees.
- [ ] **Step 5: Commit** — `git commit -m "Add the Admin area for Intrafleet admins"`

### Task 8: Bring the owner's database up to date and document it

**Files:**
- Modify: `README.md` (short "Intrafleet admins" section: `python -m app.init_db`, `python scripts/make_admin.py <email>`, what the Admin area does), `docs/TRACKERS.md` (adding trackers now happens in the Admin area; the script still works)

- [ ] **Step 1: Back up `backend/dev.db`** to the scratchpad, then run `python -m app.init_db`; expect "vehicles.tracker_assigned_at" added once and Test car 1 still on the live map.
- [ ] **Step 2: Ask the owner before running `scripts/make_admin.py` on their account** (it changes how they sign in: Admin area first, then View as client for Intrafleet Tech).
- [ ] **Step 3: Update the docs, run the full backend suite and frontend build once more.**
- [ ] **Step 4: Commit** — `git commit -m "Document the Admin area and admin setup"`
