# Geofence alerts (circle zones) — design

Approved 2026-12-23 in conversation ("Circle (centre + radius)"; zones apply per vehicle).

## Why
A fleet owner wants to know when a vehicle leaves its area (first case: Test car 1 leaving Harare) and when it
comes back, by email and in the app, without watching the map.

## Goals
- Client-level named zones: a circle (centre latitude/longitude + radius in km). Made once, used by any vehicle.
- Each vehicle picks the zones it should stay inside (company admins set this, like speed limits).
- Leaving a zone (2 readings in a row outside) → alert + email + in-app pop-up. Coming back (2 readings in a row
  inside) → a second alert + email. If the first settled reading after a zone is assigned is outside, that also
  alerts ("is outside Harare").
- Emails go to the vehicle's existing alert list (up to 10 addresses), the same list as speeding.
- Alerts page, bell and pop-ups label each alert: Speeding / Left zone / Back in zone.

## Non-goals
Drawn polygons, per-zone recipients, entry-only zones ("alert when it enters a depot"), SMS.

## Anti-goals
- An alert per GPS reading, or flapping alerts from one stray reading at the edge.
- Zones or alerts visible to another client.
- Alerts about history from before a zone was assigned or before the vehicle got its tracker.

## Approaches
1. Circle zones checked by the app's own 30-second check (chosen): one source of truth, same tested pattern as speeding.
2. Traccar geofences + its enter/exit events: zones would live in two places and Traccar must be kept in sync.
3. Drawn polygons: more accurate, more UI; the user picked circles.

## Design
- Tables: `zones` (organization_id, name, center_lat, center_lon, radius_km, deleted_at), `vehicle_zones`
  (vehicle_id, zone_id), `zone_watch` (vehicle_id, zone_id, inside: bool|null, streak, checked_until).
  `alerts.zone_id` (nullable) records which zone an alert is about.
- Rule (pure, `app/alerts/geofence.py`): distance by haversine; a reading is inside when distance <= radius.
  State changes after 2 consistent readings in a row; outputs "exit" / "enter" / "outside_at_start".
- Runner: after the speed check, for each assigned (vehicle, zone) pair read positions since `checked_until`
  (first check: now − 2 min; never before `tracker_assigned_at`; at most 1 h back), run the rule, store alerts
  (kind `zone_exit` severity warning / `zone_enter` severity info), save state, then email. One pair's error
  never stops the others.
- API: `GET/POST /zones`, `PATCH/DELETE /zones/{id}` (admin writes, everyone reads, soft delete);
  `PUT /vehicles/{id}/zones {zone_ids}` (admin); `VehicleOut.zone_ids`. Unassigning or deleting a zone drops its watch.
- Web: Records gets a "Zones" tab (name, centre, radius, vehicles using it; add/edit/remove). The vehicle's
  "Speed alert" sheet becomes "Alerts": speed limit, zones to stay inside, email list.

## Left to the builder
Copy wording, layout, the Harare preset (city centre −17.8292, 31.0522; radius suggested 20 km).
