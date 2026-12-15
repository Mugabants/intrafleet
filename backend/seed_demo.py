"""Idempotent DEMO data seed. Everything created here is fictional.
Run from the backend folder:  python seed_demo.py
Then set DEMO_MODE=true (backend/.env) so /fleet/live returns simulated, clearly-flagged positions."""
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.security import hash_password
from app.db import SessionLocal, engine
from app.models import (Base, Driver, DriverAssignment, FuelSource, FuelTransaction, MaintenanceRecord, Membership, Organization, Role, Trip, User, Vehicle)

EMAIL = "admin@intrafleet-demo.com"
PASSWORD = "ChangeMe-12345"

VEHICLES = [  # registration, name, make, model, year, category, L/100km baseline, tank, group
    ("AFB 1234", "Delivery Van 1", "Toyota", "Hiace", 2020, "Van", 11.5, 70, "Deliveries"),
    ("AFC 2345", "Delivery Van 2", "Nissan", "NV350", 2019, "Van", 11.0, 65, "Deliveries"),
    ("AGD 3456", "Hilux Site 1", "Toyota", "Hilux", 2021, "Pickup", 9.5, 80, "Field"),
    ("AGE 4567", "Hilux Site 2", "Toyota", "Hilux", 2018, "Pickup", 10.2, 80, "Field"),
    ("AHF 5678", "Isuzu Truck 1", "Isuzu", "NPR", 2017, "Truck", 18.0, 150, "Haulage"),
    ("AHG 6789", "Isuzu Truck 2", "Isuzu", "FTR", 2016, "Truck", 24.0, 200, "Haulage"),
    ("AJH 7890", "Sales Car 1", "Honda", "Fit", 2022, "Car", 6.8, 40, "Sales"),
    ("AJK 8901", "Sales Car 2", "Mazda", "Demio", 2021, "Car", 6.5, 40, "Sales"),
]
DRIVERS = ["Tendai Moyo", "Rudo Chikwanha", "Farai Ncube", "Tatenda Dube", "Chipo Sibanda", "Blessing Mutasa"]
STATIONS = ["Demo Fuel Station A", "Demo Fuel Station B", "Demo Fuel Station C"]
WORKSHOPS = ["Demo Workshop A", "Demo Workshop B"]
# group -> (origin, destinations, stops range, km range, km/h average)
ROUTES = {
    "Deliveries": ("Harare depot", ["Avondale", "Borrowdale", "Msasa", "Waterfalls", "Mabvuku", "Belvedere"], (6, 14), (35, 90), 28),
    "Haulage": ("Harare depot", ["Bulawayo", "Mutare", "Gweru", "Masvingo", "Chinhoyi"], (1, 2), (110, 440), 62),
    "Field": ("Harare office", ["Site A", "Site B", "Site C", "Site D"], (0, 0), (45, 150), 45),
    "Sales": ("Harare office", ["Customer visits north", "Customer visits east", "Customer visits south"], (3, 6), (30, 80), 25),
}
TRIP_WEEKS = 12


def main() -> None:
    Base.metadata.create_all(engine)
    rnd = random.Random(42)
    with SessionLocal() as db:
        org = db.scalar(select(Organization).where(Organization.slug == "demo"))
        if org is None:
            org = Organization(name="Demo Co (demo data)", slug="demo", is_demo=True, currency="USD")
            db.add(org); db.flush()

        user = db.scalar(select(User).where(User.email.in_([EMAIL, "admin@demo.test"])))
        if user is None:
            user = User(email=EMAIL, password_hash=hash_password(PASSWORD), full_name="Demo Admin")
            db.add(user); db.flush()
        else:
            user.email = EMAIL
        if db.scalar(select(Membership).where(Membership.user_id == user.id,
                                              Membership.organization_id == org.id)) is None:
            db.add(Membership(user_id=user.id, organization_id=org.id, role=Role.company_admin))

        if db.scalar(select(Vehicle.id).where(Vehicle.organization_id == org.id)) is not None:
            added = 0
            if db.scalar(select(Trip.id).where(Trip.organization_id == org.id)) is None:
                vehicles = list(db.scalars(select(Vehicle).where(Vehicle.organization_id == org.id,
                                                                 Vehicle.deleted_at.is_(None))))
                added = seed_trips(db, org, vehicles, rnd)
            db.commit()
            print(f"Demo data already present{f'; added {added} demo trips' if added else ''}. Login: {EMAIL} / {PASSWORD}")
            return

        drivers = [Driver(organization_id=org.id, full_name=n, phone=f"+2637710000{i:02d}",
                          licence_number=f"DL-{1000 + i}",
                          licence_expiry=(datetime.now().date() + timedelta(days=rnd.randint(20, 700))))
                   for i, n in enumerate(DRIVERS)]
        db.add_all(drivers); db.flush()

        vehicles = []
        for i, (reg, name, make, model, yr, cat, base, tank, grp) in enumerate(VEHICLES):
            vehicles.append(Vehicle(
                organization_id=org.id, registration=reg, name=name, make=make, model=model, year=yr,
                category=cat, fuel_type="diesel" if cat in ("Truck", "Pickup") else "petrol",
                tank_capacity_l=tank, baseline_l_per_100km=base, group_name=grp,
                odometer_km=rnd.randint(20_000, 180_000), traccar_device_id=None,  # no real device
                # one vehicle per driver; the rest start unassigned
                assigned_driver_id=drivers[i].id if i < len(drivers) else None,
                insurance_expiry=datetime.now().date() + timedelta(days=rnd.randint(10, 300)),
                licence_expiry=datetime.now().date() + timedelta(days=rnd.randint(10, 300))))
        db.add_all(vehicles); db.flush()
        db.add_all(DriverAssignment(organization_id=org.id, vehicle_id=v.id, driver_id=v.assigned_driver_id)
                   for v in vehicles if v.assigned_driver_id)

        now = datetime.now(timezone.utc)
        today = now.date()
        for i, v in enumerate(vehicles):
            # ~30 days of fuel purchases, oldest first, with odometer readings that climb to today's reading
            when = sorted((now - timedelta(days=rnd.randint(0, 29), hours=rnd.randint(0, 12))
                           for _ in range(rnd.randint(3, 6))))
            fills = [round(rnd.uniform(0.45, 0.9) * float(v.tank_capacity_l), 1) for _ in when]
            l_per_km = float(v.baseline_l_per_100km) * rnd.uniform(0.92, 1.2) / 100  # some run worse than expected
            odo = float(v.odometer_km) - sum(fills[1:]) / l_per_km
            for k, (t, litres) in enumerate(zip(when, fills)):
                if k:
                    odo += litres / l_per_km
                price = round(rnd.uniform(1.45, 1.65), 3)  # fictional USD price per litre
                db.add(FuelTransaction(
                    organization_id=org.id, vehicle_id=v.id, driver_id=v.assigned_driver_id, occurred_at=t,
                    litres=litres, price_per_litre=price, total_cost=round(litres * price, 2),
                    currency="USD", station=rnd.choice(STATIONS), odometer_km=round(odo), source=FuelSource.purchased,
                    notes="DEMO DATA"))
            # last service, with the next one due 10,000 km (heavy: 15,000 km) later
            interval = 15_000 if v.category == "Truck" else 10_000
            done_at = float(v.odometer_km) - rnd.randint(2_000, interval + 1_500)  # some are overdue
            db.add(MaintenanceRecord(
                organization_id=org.id, vehicle_id=v.id, kind="service", status="completed",
                description=f"{interval:,} km service: oil, filters, brakes checked", performed_on=today - timedelta(days=rnd.randint(20, 120)),
                odometer_km=round(done_at), cost=round(rnd.uniform(120, 480), 2), currency="USD", workshop=rnd.choice(WORKSHOPS),
                next_due_km=round(done_at) + interval, next_due_on=today + timedelta(days=rnd.randint(-10, 150)),
                notes="DEMO DATA"))
            if i == 2:  # one vehicle off the road
                v.status = "in_workshop"
                db.add(MaintenanceRecord(
                    organization_id=org.id, vehicle_id=v.id, kind="repair", status="in_workshop",
                    description="Clutch replacement", performed_on=today - timedelta(days=2), workshop=rnd.choice(WORKSHOPS),
                    notes="DEMO DATA"))
        db.flush()
        n_trips = seed_trips(db, org, vehicles, rnd)
        db.commit()
    print(f"Seeded demo org with {len(VEHICLES)} vehicles, {len(DRIVERS)} drivers, fuel purchases, service history "
          f"and {n_trips} trips.")
    print(f"Login: {EMAIL} / {PASSWORD}")


def seed_trips(db, org, vehicles, rnd) -> int:
    """About 12 weeks of weekday trips, plus today's and tomorrow's board. Punctuality improves a little over
    time so the trends have a shape. Times are UTC (working day 06:00-16:00 UTC, 08:00-18:00 in Harare)."""
    now = datetime.now(timezone.utc)
    today0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    count = 0
    for day in range(-TRIP_WEEKS * 7, 2):
        d0 = today0 + timedelta(days=day)
        if d0.weekday() >= 5:
            continue
        progress = (day + TRIP_WEEKS * 7) / (TRIP_WEEKS * 7)  # 0 at the start, 1 today
        for v in vehicles:
            if v.status == "in_workshop" and day >= -2:
                continue
            origin, places, (s_lo, s_hi), (k_lo, k_hi), speed = ROUTES.get(v.group_name or "", ROUTES["Deliveries"])
            t = d0 + timedelta(hours=6, minutes=rnd.choice([0, 15, 30, 45, 60, 90]))
            for _ in range(rnd.choice([0, 1, 1, 1, 2]) if v.group_name != "Haulage" else rnd.choice([0, 1, 1])):
                km = rnd.randint(k_lo, k_hi)
                stops = rnd.randint(s_lo, s_hi)
                planned = timedelta(minutes=round(km / speed * 60 + stops * 12, -1))
                if t + planned > d0 + timedelta(hours=17):
                    break
                trip = Trip(organization_id=org.id, vehicle_id=v.id, driver_id=v.assigned_driver_id,
                            reference=f"DEMO-{count + 1:04d}", origin=origin, destination=rnd.choice(places),
                            planned_departure=t, planned_arrival=t + planned, planned_distance_km=km, stops=stops,
                            notes="DEMO DATA")
                late_odds = 0.22 - 0.12 * progress
                dep = t + timedelta(minutes=max(-5, round(rnd.gauss(4, 6))))
                run = planned * rnd.uniform(0.85, 1.05) + (timedelta(minutes=rnd.randint(15, 70)) if rnd.random() < late_odds else timedelta())
                arr = dep + run
                if arr <= now:
                    failed = sum(rnd.random() < 0.03 - 0.015 * progress for _ in range(stops))
                    trip.status, trip.actual_departure, trip.actual_arrival = "completed", dep, arr
                    trip.delivered, trip.failed = stops - failed, failed
                elif dep <= now:
                    trip.status, trip.actual_departure = "in_progress", dep
                db.add(trip)
                count += 1
                t = t + planned + timedelta(minutes=rnd.choice([30, 45, 60]))
    return count


if __name__ == "__main__":
    main()
