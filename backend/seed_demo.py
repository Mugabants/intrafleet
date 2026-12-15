"""Idempotent DEMO data seed. Everything created here is fictional.
Run from the backend folder:  python seed_demo.py
Then set DEMO_MODE=true (backend/.env) so /fleet/live returns simulated, clearly-flagged positions."""
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.security import hash_password
from app.db import SessionLocal, engine
from app.models import (Base, Driver, DriverAssignment, FuelSource, FuelTransaction, Membership, Organization, Role, User, Vehicle)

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
            db.commit()
            print(f"Demo data already present. Login: {EMAIL} / {PASSWORD}")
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
        for v in vehicles:
            for _ in range(rnd.randint(3, 6)):  # ~30 days of fuel purchases
                litres = round(rnd.uniform(0.45, 0.9) * float(v.tank_capacity_l), 1)
                price = round(rnd.uniform(1.45, 1.65), 3)  # fictional USD price per litre
                db.add(FuelTransaction(
                    organization_id=org.id, vehicle_id=v.id, driver_id=v.assigned_driver_id,
                    occurred_at=now - timedelta(days=rnd.randint(0, 29), hours=rnd.randint(0, 12)),
                    litres=litres, price_per_litre=price, total_cost=round(litres * price, 2),
                    currency="USD", station=rnd.choice(STATIONS), source=FuelSource.purchased,
                    notes="DEMO DATA"))
        db.commit()
    print(f"Seeded demo org with {len(VEHICLES)} vehicles, {len(DRIVERS)} drivers and fuel purchases.")
    print(f"Login: {EMAIL} / {PASSWORD}")


if __name__ == "__main__":
    main()
