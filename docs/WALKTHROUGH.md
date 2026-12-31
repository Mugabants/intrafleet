# Intrafleet walkthrough

A tour of the operations console, page by page. The screenshots were taken on 30 December 2026 from a separate demo copy
of the app ("Demo Co (demo data)"): 8 vehicles and 6 drivers around Harare, about 12 weeks of trips, a month of refuels
and a service history. Everything in them is fictional: people, vehicles, trackers and drives.

The positions came from a simulated tracker feed, and the app worked out the alerts, distances and replays from it as it
would for real trackers. No emails were sent. Every other figure is worked out from the records in the database, except
idle time on the Fuel page, which is sample data.

The menu has six entries. Related pages are tabs inside them:

- **Overview**
- **Tracking**: Live map, Replay, Distance & speed
- **Alerts**
- **Fleet**: Vehicles, Drivers, Trips, Maintenance, Fuel, Expenses, Zones
- **Reports**: Report, Analytics
- **Team** (admins)

A number next to **Fleet** counts drivers, trips and vehicles needing attention, and the tabs show which.

To try the app locally, see [Run it yourself](#run-it-yourself) at the end.

## Contents

1. [Sign in](#1-sign-in)
2. [Overview](#2-overview)
3. [Live map](#3-live-map)
4. [Replay](#4-replay)
5. [Distance and speed](#5-distance-and-speed)
6. [Alerts](#6-alerts)
7. [Trips](#7-trips)
8. [Drivers](#8-drivers)
9. [Maintenance](#9-maintenance)
10. [Fuel and energy](#10-fuel-and-energy)
11. [Reports](#11-reports)
12. [Analytics](#12-analytics)
13. [Vehicles, zones and records](#13-vehicles-zones-and-records)
14. [Team and invitations](#14-team-and-invitations)
15. [Admin area](#15-admin-area)
16. [Who can do what](#who-can-do-what)

---

## 1. Sign in

![Sign-in page](screenshots/01-sign-in.png)

Staff sign in with the email and password their admin set up, or that they chose when accepting an
invitation. The session is kept in an httpOnly cookie, so a page reload keeps them signed in.

**Forgot password?** emails a link to choose a new password. It works once, for one hour, and signs out every other
browser.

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

## 3. Live map

![Live map with the vehicle list and one vehicle's details](screenshots/03-live-fleet.png)

Every vehicle on the map, refreshed every 5 seconds, with a searchable list filtered by state. Selecting a vehicle draws
its recent trail and shows its road, area, driver, speed and last report. While it is parked, the panel shows the last road
it drove on. Road and area names cover Zimbabwe only.

Where a relay is fitted, fleet managers and admins can press **Cut off engine** on a parked vehicle's card, and turn it back
on later. The app asks them to confirm first, refuses while the vehicle is moving, and shows *Cut off* once the tracker has
answered. If the tracker doesn't answer, the app sends the command again, as long as the vehicle is still parked. See [ENGINE-CUTOFF.md](ENGINE-CUTOFF.md) for fitting and testing it.

![Confirming an engine cut-off](screenshots/23-cut-off-engine.png)

With real trackers connected (Traccar), positions are live. In demo mode they are simulated and the page says so.

## 4. Replay

![Replaying a truck's drive from Chegutu to Harare](screenshots/04-replay.png)

Opens on a vehicle's last drive and plays its recorded path on the map, with the time and speed at each point. The list
shows each drive of the day with its distance, top speed and average speed. Any earlier day can be picked, and playback
runs at 10 to 120 times real speed.

## 5. Distance and speed

![Distance and speed over one month](screenshots/05-distance-speed.png)

How far each vehicle went and how fast, worked out from the trackers' recorded positions: today, 1 or 2 weeks, a month, all
time or chosen dates. Average speed counts only the time spent moving. Driving is credited to whoever was assigned to the
vehicle at the time.

## 6. Alerts

![Alerts for a truck that left Harare and came back](screenshots/06-alerts.png)

Raised when a vehicle:

- stays over its speed limit;
- leaves one of its zones, or comes back into it;
- enters a town while it is outside all its zones.

New alerts also show on the bell, as a pop-up while the app is open, and by email to the addresses set for that vehicle.
**Mark seen** clears one from the open list, and **All** shows the earlier ones too.

## 7. Trips

![Trips: today's trips with on-time readings and 30-day trend](screenshots/07-routes.png)

Dispatch's board for yesterday, today, tomorrow or the next 7 days:

- **Readings**: on-time arrivals (within 10 minutes of the planned arrival), trips under way on schedule,
  delivery success (delivered against failed drops) and average delay when late.
- **Trip list** with planned and actual times. Fleet managers and admins can **Start** a trip (it takes the
  vehicle's odometer as the start reading), mark it **Arrived**, edit or cancel it.
- **On-time trend** for the last 30 days.

![Planning a trip](screenshots/08-plan-trip.png)

**Plan trip** opens this form: vehicle (the driver fills in from the vehicle's assignment), from, to, planned
times, distance, number of drops and a reference. Setting the status to Completed logs a trip that has already
happened. When a trip is marked arrived, the end odometer gives the real distance and moves the vehicle's
odometer forward. A vehicle can only be on one trip at a time.

## 8. Drivers

![Drivers and compliance](screenshots/09-drivers.png)

The driver roster with licence status (compliant, expiring within 30 days, expired, not recorded), which
vehicle each person drives, and filters for active drivers, those needing attention and those without a
vehicle. Selecting a driver shows their documents, recent assignments and fuel over the last 30 days.

## 9. Maintenance

![Maintenance and availability](screenshots/10-maintenance.png)

Service status for every vehicle, worked out from its odometer and the next due point (km or date) on its
last completed service: available, due soon (within 1,000 km or 14 days), overdue, in the workshop or no
schedule. Also shows what's in the workshop now and maintenance spend over the last 90 days.

## 10. Fuel and energy

![Fuel and energy](screenshots/11-fuel.png)

Litres bought per day, what was spent and the average price, and **fuel efficiency per vehicle**:
litres bought after the first odometer reading, over the distance between the first and last reading,
compared with the vehicle's expected L/100 km. The idle-time panel is still sample data (marked as such)
because it needs ignition events from the trackers.

## 11. Reports

![Operations report](screenshots/12-reports.png)

The readings as a table with actual, target and status; spend per month for six months and a breakdown by
category for this month, last month or the last 90 days (each currency kept separate, never converted); and
the full needs-attention list with an urgent/watch filter. **Export CSV** downloads all three; **Print**
gives a paper copy.

## 12. Analytics

![Analytics: 12-week trends](screenshots/13-analytics.png)

Week-by-week trends over 12 weeks: on-time arrivals, delivery success, vehicles in use (share of
vehicle-days with at least one trip) and cost per km (recorded costs over the distance of finished trips).
Below: on-time rate per driver and distance per vehicle over the last 30 days.

## 13. Vehicles, zones and records

![Vehicles](screenshots/14-records-vehicles.png)

Where the team enters and corrects data, under **Fleet**. **Vehicles** has a driver picker on every row, so assigning
someone is one click. **Zones** and **Expenses** have their own tabs. For drivers, trips, fuel and maintenance, the tab
opens the summary, and a button there opens the records.
Assignment history is kept, and a driver holds one vehicle at a time.

![Setting a vehicle's speed limit, zones and alert addresses](screenshots/15-vehicle-alerts.png)

**Alerts** on a vehicle's row sets its speed limit, the zones it must stay inside, and who gets a text or an email. Only
company admins can change these.

![Zones](screenshots/16-records-zones.png)

A zone is a circle: a centre point and a radius. One zone can be used for many vehicles.

![Trip records](screenshots/17-records-trips.png)

**All trips** on the Trips tab lists every trip from the last 100 days and ahead, with the same Start, Arrived, Edit and
Cancel actions as the summary.

## 14. Team and invitations

![Team page](screenshots/18-team.png)

Company admins see who has access and what they can do, change roles and remove people (removal ends their
access at once). Admins can't demote or remove themselves.

**Reset password** emails someone a one-time link to choose a new password, which works for 4 hours. The admin can also
copy the link and send it by WhatsApp, unless that person also belongs to another company. Their old password works until
they use the link.

![Inviting someone](screenshots/19-invite.png)

**Invite someone** takes an email, an optional name and a role, then emails them a one-time link. The link
is also shown, to copy and send by WhatsApp or SMS. The link lasts 7 days and works once. The person opening it picks a password (or uses
the one for their existing account) and is signed straight in.

## 15. Admin area

For the Intrafleet team only; clients never see it.

![Admin area: clients](screenshots/20-admin-clients.png)

**Clients** lists every company. **New client** creates one and invites its first admin. **View as client** opens the app as
that client sees it, with a banner, and anything changed there is logged under the Intrafleet admin's name.

![Admin area: trackers](screenshots/21-admin-trackers.png)

**Trackers** lists every tracker with its IMEI, model, last report and client. Trackers are added here, then assigned to a
client's vehicle, moved or unassigned. A client never sees a tracker's history from before they got it. **Engine cut-off**
marks a vehicle whose relay is fitted, which gives that client the button on the live map.

![Marking a vehicle whose relay is fitted](screenshots/24-relay-fitted.png)

The third tab, **Admins**, invites and removes other Intrafleet admins. It also shows who has two-step sign-in set up,
and resets it for someone who lost their phone. **Reset password** emails another admin a link.
For a client's staff, use **View as client** and open the client's Team page.

Intrafleet admins sign in with their password and a code from an authenticator app. They connect the app the first time
they sign in, and save ten recovery codes for the day they don't have their phone. **Email me a code** on the sign-in page
sends one by email instead.

The code box signs in as soon as it has six digits. Phones and password managers that hold the code, such as Apple's
Passwords app, offer to fill it in. With an app that only copies codes, such as Google Authenticator, copy the code and
press **Paste**.

The shield button, next to **Sign out**, opens your own two-step sign-in. There you connect a new phone or another app, and
get new recovery codes. Each change takes a code from the app, a recovery code, or your password and a code by email.

![Your two-step sign-in](screenshots/22-two-step.png)

## Who can do what

| | Viewer | Fleet manager | Admin |
|---|:---:|:---:|:---:|
| See every page and report | ✓ | ✓ | ✓ |
| Plan and run trips, log refuels, maintenance and expenses | | ✓ | ✓ |
| Add and edit drivers, assign drivers to vehicles | | ✓ | ✓ |
| Cut off a parked vehicle's engine and turn it back on, where fitted | | ✓ | ✓ |
| Add or remove vehicles; set speed limits, zones and alert emails | | | ✓ |
| Invite people, change roles, reset passwords, remove people | | | ✓ |

Linking a tracker to a vehicle is done by Intrafleet admins, in the Admin area.

## Run it yourself

```powershell
cd backend
python -m pip install -r requirements-dev.txt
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
`backend/.env` for simulated vehicle positions. Demo mode has no recorded drives, so Alerts, Replay and Distance & speed
stay empty there: they need trackers. The demo login is for local use only: its password is in this
repository, so real deployments should use their own admin account.

## Not shown yet

- Real idle time and harsh driving: they need more data from the trackers.
- People who belong to more than one organisation always sign in to their first one.
