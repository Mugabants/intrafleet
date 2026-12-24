# Intrafleet walkthrough

A tour of the operations console, page by page. The screenshots were taken on 17 December 2026 from a freshly
seeded demo organisation ("Demo Co (demo data)"): 8 vehicles and 6 drivers around Harare, about 12 weeks of
trips, a month of refuels and a service history. Everything in them is fictional. Vehicle positions on the
map are simulated (demo mode). Every other figure is worked out from the records in the database, except idle time on
the Fuel page, which is sample data.

The text was updated on 24 December 2026. Pages added since the screenshots were taken are described in
[Newer pages](#12-newer-pages), and the menu in the pictures doesn't show them.

To see the same thing locally, see [Run it yourself](#run-it-yourself) at the end.

## Contents

1. [Sign in](#1-sign-in)
2. [Overview](#2-overview)
3. [Live fleet](#3-live-fleet)
4. [Routes and trips](#4-routes-and-trips)
5. [Drivers](#5-drivers)
6. [Maintenance](#6-maintenance)
7. [Fuel and energy](#7-fuel-and-energy)
8. [Reports](#8-reports)
9. [Analytics](#9-analytics)
10. [Records](#10-records)
11. [Team and invitations](#11-team-and-invitations)
12. [Newer pages](#12-newer-pages): alerts, replay, distance and speed, zones, admin area
13. [Who can do what](#who-can-do-what)

---

## 1. Sign in

![Sign-in page](screenshots/01-sign-in.png)

Staff sign in with the email and password their admin set up, or that they chose when accepting an
invitation. The session is kept in an httpOnly cookie, so a page reload keeps them signed in.

## 2. Overview

![Overview: readings, live map, work queue, maintenance and spend](screenshots/02-overview.png)

The control desk. From top to bottom:

- **Six readings against target**: fleet available, serviced on schedule, driver licences valid, vehicles with
  a driver, vehicle papers (insurance and licence disc) in date, and fuel use against each vehicle's expected
  L/100 km. Green is on target, amber is close, red is off target.
- **Live map** and the **operating state** of the fleet (moving, idling, parked, offline), with counts of
  active drivers, vehicles without a driver and vehicles in the workshop.
- **Work queue**: what needs someone's attention, urgent first. Urgent means an overdue service, an expired
  driver licence, insurance or licence disc, or a tracker that has been silent for over an hour. Watch means
  something due within 30 days, a vehicle in the workshop or a missing date. Each row links to where it's fixed.
- **Maintenance** shortlist and **spend this month**, split by category.

The bell in the top bar counts open alerts and lists the latest ones. It also links to the other urgent items, which are
on the Reports page.

## 3. Live fleet

![Live fleet map with vehicle list](screenshots/03-live-fleet.png)

Every vehicle on the map, refreshed every 5 seconds, with a searchable list filtered by state. Each vehicle
shows its current driver from the assignment records. With real trackers connected (Traccar), positions are
live; in demo mode they are simulated and the page says so. Selecting a vehicle shows the road and area it is in, or the
last road it drove on while it is parked (Zimbabwe only).

## 4. Routes and trips

![Routes: today's trips with on-time readings and 30-day trend](screenshots/04-routes.png)

Dispatch's board for yesterday, today, tomorrow or the next 7 days:

- **Readings**: on-time arrivals (within 10 minutes of the planned arrival), trips under way on schedule,
  delivery success (delivered against failed drops) and average delay when late.
- **Trip list** with planned and actual times. Fleet managers and admins can **Start** a trip (it takes the
  vehicle's odometer as the start reading), mark it **Arrived**, edit or cancel it.
- **On-time trend** for the last 30 days.

![Planning a trip](screenshots/05-plan-trip.png)

**Plan trip** opens this form: vehicle (the driver fills in from the vehicle's assignment), from, to, planned
times, distance, number of drops and a reference. Setting the status to Completed logs a trip that has already
happened. When a trip is marked arrived, the end odometer gives the real distance and moves the vehicle's
odometer forward. A vehicle can only be on one trip at a time.

## 5. Drivers

![Drivers and compliance](screenshots/06-drivers.png)

The driver roster with licence status (compliant, expiring within 30 days, expired, not recorded), which
vehicle each person drives, and filters for active drivers, those needing attention and those without a
vehicle. Selecting a driver shows their documents, recent assignments and fuel over the last 30 days.

## 6. Maintenance

![Maintenance and availability](screenshots/07-maintenance.png)

Service status for every vehicle, worked out from its odometer and the next due point (km or date) on its
last completed service: available, due soon (within 1,000 km or 14 days), overdue, in the workshop or no
schedule. Also shows what's in the workshop now and maintenance spend over the last 90 days.

## 7. Fuel and energy

![Fuel and energy](screenshots/08-fuel.png)

Litres bought per day, what was spent and the average price, and **fuel efficiency per vehicle**:
litres bought after the first odometer reading, over the distance between the first and last reading,
compared with the vehicle's expected L/100 km. The idle-time panel is still sample data (marked as such)
because it needs ignition events from the trackers.

## 8. Reports

![Operations report](screenshots/09-reports.png)

The readings as a table with actual, target and status; spend per month for six months and a breakdown by
category for this month, last month or the last 90 days (each currency kept separate, never converted); and
the full needs-attention list with an urgent/watch filter. **Export CSV** downloads all three; **Print**
gives a paper copy.

## 9. Analytics

![Analytics: 12-week trends](screenshots/10-analytics.png)

Week-by-week trends over 12 weeks: on-time arrivals, delivery success, vehicles in use (share of
vehicle-days with at least one trip) and cost per km (recorded costs over the distance of finished trips).
Below: on-time rate per driver and distance per vehicle over the last 30 days.

## 10. Records

![Records: vehicles](screenshots/11-records-vehicles.png)

Where the team enters and corrects data, one tab per record type: **Vehicles** (with a driver picker on every
row, so assigning someone is one click), **Drivers**, **Trips**, **Fuel**, **Maintenance** and **Expenses**.
Assignment history is kept, and a driver holds one vehicle at a time.

![Records: trips](screenshots/12-records-trips.png)

The Trips tab lists every trip from the last 100 days and ahead, with the same Start, Arrived, Edit and
Cancel actions as the Routes page.

## 11. Team and invitations

![Team page](screenshots/13-team.png)

Company admins see who has access and what they can do, change roles and remove people (removal ends their
access at once). Admins can't demote or remove themselves.

![Inviting someone](screenshots/14-invite.png)

**Invite someone** takes an email, an optional name and a role, then emails them a one-time link. The link
is also shown, to copy and send by WhatsApp or SMS. The link lasts 7 days and works once. The person opening it picks a password (or uses
the one for their existing account) and is signed straight in.

## 12. Newer pages

- **Alerts**: speeding, leaving a zone, coming back, and each town entered while outside every zone. New alerts also show
  on the bell, as a pop-up while the app is open, and by email to the addresses set for that vehicle.
- **Replay**: opens on a vehicle's last drive and plays its recorded path on the map. Any earlier day can be picked.
- **Distance & speed**: distance, driving time, top speed and average speed per vehicle and driver, for today, 1 or 2
  weeks, a month, all time or chosen dates.
- **Records → Zones**: circles a vehicle should stay inside. Each vehicle's zones, speed limit and alert emails are set
  under Records → Vehicles → Alerts.
- **Admin area**: for Intrafleet admins only. Clients, trackers, other admins, and "View as client".

## Who can do what

| | Viewer | Fleet manager | Admin |
|---|:---:|:---:|:---:|
| See every page and report | ✓ | ✓ | ✓ |
| Plan and run trips, log refuels, maintenance and expenses | | ✓ | ✓ |
| Add and edit drivers, assign drivers to vehicles | | ✓ | ✓ |
| Add or remove vehicles; set speed limits, zones and alert emails | | | ✓ |
| Invite people, change roles, remove people | | | ✓ |

Linking a tracker to a vehicle is done by Intrafleet admins, in the Admin area.

## Run it yourself

```powershell
cd backend
python -m pip install -r requirements.txt
python -m app.init_db
python seed_demo.py
uvicorn app.main:app --reload
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 and sign in with the demo login printed by `seed_demo.py`. Set `DEMO_MODE=true` in
`backend/.env` for simulated vehicle positions. The demo login is for local use only: its password is in this
repository, so real deployments should use their own admin account.

## Not shown yet

- Real idle time and harsh driving: they need more data from the trackers.
- People who belong to more than one organisation always sign in to their first one.
