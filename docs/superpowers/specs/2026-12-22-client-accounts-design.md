# Client accounts and Intrafleet admins: design

Date: 22 December 2026. Status: draft, waiting for the owner's approval.

## Why

Intrafleet installs trackers for several client companies. Each client should sign in and see only their own vehicles. Today a new client, user or tracker needs a command-line script (`backend/scripts/add_tracker.py`), run by someone with access to the server. The Intrafleet team should be able to do all of this from the web app: create client accounts, give trackers to clients, and add other team members as Intrafleet admins.

This is the first of two projects. The second, alerts (speed limit and geofence SMS sent from the tracker's own SIM), comes after it and is out of scope here. One decision from it affects this project: clients will be able to set their own alerts, so client admins keep full control of their own vehicles' settings.

## What exists today

- **Clients are already separate.** An `Organization` is a client company. Every client-owned table has `organization_id`, and every client route goes through `tenant()` in `backend/app/api/deps.py`, which scopes queries to the signed-in user's organization. `backend/tests/integration/test_tenant_isolation.py` tests this.
- **Roles within a client:** `company_admin`, `fleet_manager`, `viewer` (`Membership.role`). Client admins invite their own staff from the Team page (`backend/app/api/team.py`, `frontend/src/app/dashboard/team`). There's no email sending, so an invitation returns a one-time link that the admin copies and passes on (`frontend/src/app/invite`).
- **Platform admin flag exists but does nothing useful yet.** `User.is_super_admin` exists, and `get_principal` gives such a user `Principal(user, org_id=None, Role.super_admin)`. `tenant()` then refuses every client route with "use /platform routes", but no `/platform` routes exist and the frontend has no admin area. `/auth/me` also uses `tenant()`, so a super admin can't even load the app. No user is a super admin today.
- **Trackers:** a tracker is a Traccar device. A `Vehicle` links to it through `traccar_device_id`, which is unique across the whole platform (also across soft-deleted vehicles). Positions, trips and trails are read from Traccar by device id and time range.
- **Data now:** two organizations: `demo` (sample data, `is_demo`) and `intrafleet` ("Intrafleet Tech", the owner's own test fleet with Test car 1, a real FMC920). The owner's account is `company_admin` of `intrafleet`.

## Goals

1. Intrafleet admins have an **Admin** area in the web app, which only they can see.
2. From it they can:
   - list clients, with each client's number of vehicles, number of users and when it was created;
   - **create a client**: company name, plus the name and email of the client's first user, who becomes that client's admin. The app shows a one-time invite link to copy, like the existing team invites;
   - **add a tracker** by IMEI, with its model, so it shows up in Traccar and in the app without the script;
   - see **unassigned trackers**: devices in Traccar that no vehicle uses, with when each last reported;
   - **assign a tracker to a client**, either creating a vehicle there (registration and name) or putting it on one of the client's existing vehicles;
   - **move a tracker** to another client or back to unassigned;
   - **open a client's view**: see the app exactly as that client sees it, with a clear banner and a way back to the Admin area;
   - **manage Intrafleet admins**: invite a team member as an admin, see the list, and remove an admin.
3. Client admins keep managing their own staff through the existing Team page. Nothing changes for client users, except that they can't see trackers that aren't theirs (as today).

## Non-goals

- Billing, plans or subscriptions (the `Plan` and `Subscription` tables stay unused).
- Sending emails. Invite links are still copied by hand.
- Deleting or suspending a client. That can come later.
- Clients registering themselves.
- Alerts, which are the next project.

## Anti-goals (would make this a failure even if it works)

- A client seeing anything of another client's: vehicles, positions, trails, trips, users, or a tracker's history from before it was theirs.
- A client user becoming an Intrafleet admin by any route the client controls (for example the Team page or an invite link the client created).
- An Intrafleet admin changing a client's data while "viewing as" that client without it being recorded who did it.

## Rules

- **Who is an Intrafleet admin:** a user with `is_super_admin = true`. The first one is made with a new script (`scripts/make_admin.py <email>`), run once by the owner. After that, admins invite other admins from the Admin area. *(My call: the owner's own account becomes the first admin, and "Intrafleet Tech" stays a normal client account holding the test fleet.)*
- An admin can't remove themselves, and the last admin can't be removed.
- **Viewing as a client:** the admin's session switches to that client and gets the client admin's abilities (they can change things, as the owner may want to set up a client's vehicles or alerts for them). Every action is audit-logged with the admin's own user id and a flag saying they were viewing as the client. The banner stays visible on every page while viewing as a client.
- **Tracker history belongs to whoever had the tracker at the time.** When a tracker moves from client A to client B:
  - A's vehicle stays active in A's account, with no tracker; its trips, fuel and maintenance records stay with it. *(My call: not soft-deleted, so A can keep using the vehicle and get a tracker back on it later.)*
  - B's vehicle gets the tracker: either a new vehicle or one B already has (see Assign below);
  - B never sees positions, trails, trips or reports from before the moment of assignment. Every Traccar query for a vehicle starts no earlier than when that vehicle got its tracker.
- **Only Intrafleet admins link trackers to vehicles.** Today a client admin can type a Traccar device id into the vehicle form (`POST /vehicles`, the vehicle update in `records.py`, `VehiclesTab.tsx`). Device ids are small sequential numbers, so a client could claim another client's tracker and see its history. Client routes must no longer accept or change `traccar_device_id`; clients see which tracker a vehicle has, read-only. *(My call, from the first anti-goal. Clients keep control of every other vehicle setting, and of alerts in the next project.)*
- **Assign** offers both: create a new vehicle in the client's account, or put the tracker on a vehicle the client already has (for a client who typed their vehicles in first, or a faulty tracker being replaced). *(My call.)*
- **Deactivating a vehicle frees its tracker.** When a client deactivates (soft-deletes) a vehicle, its tracker link is removed and the tracker shows as unassigned in the Admin area, with the time it was freed. *(My call: otherwise the tracker stays tied to a vehicle no one can see.)*
- **Intrafleet admins who are also in a client:** an admin always signs in to the Admin area and reaches any client, their own test fleet included, through "View as client", where edits are logged as theirs. An admin invite to an email that already belongs to a client user is refused with a clear message, so no one loses their client access by surprise. *(My call.)*
- **One tracker, one vehicle:** a tracker can only be assigned to one client at a time (the existing unique `traccar_device_id`). Moving it frees it from the old vehicle first.
- The demo organization is shown in the client list with a "Demo" label and can't receive real trackers.
- Admin pages and admin API routes refuse everyone except Intrafleet admins, including client admins.

## What it looks like

**Admin area** (new sidebar section for Intrafleet admins only):

```
Admin
  Clients    Trackers    Admins

Clients                                   [ New client ]
  Name                 Vehicles   Users   Created
  Intrafleet Tech      1          1       13 Nov 2026   [ View as client ]
  Demo fleet  (Demo)   12         1       13 Nov 2026   [ View as client ]

Trackers                                  [ Add tracker ]
  IMEI              Model    Last report     Client            
  866107082317872   FMC920   2 min ago       Intrafleet Tech   [ Move ]
  350612345678901   FMC920   never           Unassigned        [ Assign ]
```

**Viewing as a client:** the normal dashboard, with a banner across the top: "You're viewing Intrafleet Tech as an Intrafleet admin. [Back to Admin]".

**Sign-in:** an Intrafleet admin lands on the Admin area. A client user lands on the dashboard, as now.

## Approaches considered

1. **Admin area on top of the existing organizations (chosen).** Clients are already organizations, and all data is already scoped by `tenant()`. This adds platform routes, an "acting as" session for admins, and admin pages. It keeps one app, one login and one database, and reuses the tested isolation.
2. **A separate copy of the app per client.** Strong separation, but every update and every new client means deploying and running another copy. Too costly for a small team.
3. **Traccar's own users and device permissions.** Traccar can limit which devices a user sees, but client logins would then live outside the app, and drivers, trips, fuel and team management wouldn't follow them. It would split the product in two.

The owner agreed there's one sensible way and approved approach 1.

## Constraints and notes for the builder

- **Backend:** FastAPI, SQLAlchemy, SQLite in development (`backend/dev.db`), tests with pytest (`backend/tests`). There is no migrations folder, so new columns need the same handling the project uses today for schema changes (check how `dev.db` was last updated; a small upgrade step for the existing database is needed, because it holds real data).
- **Frontend:** Next.js 15 / React 19 / TanStack Query, in `frontend/src`. The sidebar items are in `components/ops/AppShell.tsx`; the Team page is the model for list-and-invite pages.
- **Sessions:** access tokens carry `org` and `role` (`create_access_token`). `/auth/refresh` currently picks the user's first membership and drops any chosen organization; for an admin viewing as a client, refresh must keep the chosen client (or return the admin to the Admin area cleanly, never to a wrong client).
- `/auth/me` must work for an admin with no client selected, and tell the frontend that the user is an Intrafleet admin and which client (if any) they are viewing.
- `tenant()` must accept an admin who is viewing as a client, with that client's id as `org_id`.
- Platform invitations need a home: `Invitation.organization_id` is required today. Either allow it to be empty for admin invites, with a flag, or use a separate table. Accepting an admin invite sets `is_super_admin`. A client admin must not be able to create one.
- "Add tracker" does what step 3 of `scripts/add_tracker.py` does (create or find the Traccar device by IMEI). The script keeps working.
- Vehicles that already have a tracker when this ships get no start limit (their history is already theirs).
- Assigning needs the time the vehicle got its tracker (a new column on `Vehicle`), and every Traccar call that reads history (`fleet_trails`, trips, reports, analytics, the 60-second movement check) must clamp its start to it.
- Audit entries go through `audit()` in `deps.py`; never put tokens or emails in `detail`.
- Tests to add: a client admin can't set or change a vehicle's tracker through any client route; deactivating a vehicle frees its tracker; admin-only access for every new route (client admin, fleet manager, viewer and signed-out all refused); viewing as a client sees only that client; a moved tracker's old history isn't visible to the new client; a client can't create an admin invite; last-admin and self-removal are refused.
- Commits must not include a Co-Authored-By line (owner's standing instruction).

## Left to the builder

- Exact page layout and wording, following the existing dashboard style.
- Table and column names, and route paths (suggested: `/platform/...` for admin routes).
- Whether "Add tracker" and "Assign" are one step or two in the UI, as long as both are possible.
