"""Register a GPS tracker and link it to a vehicle. Run from the backend folder:

    python scripts/add_tracker.py --org-slug intrafleet --org-name "Intrafleet Tech" \
        --admin-email you@example.com \
        --imei 350612345678901 --registration "ABC 1234" --name "Isuzu Truck 1" --model FMC650

What it does, each step skipped if already done (safe to run again):
  1. Finds the organization by --org-slug, or creates it when --org-name is given.
  2. With --admin-email: creates that user and makes them the org's admin (asks for a password).
  3. Adds the tracker to Traccar, using its IMEI as Traccar's identifier, or finds it there.
  4. Creates the vehicle (or updates the one with that registration) and links it to the tracker.

Reads the same settings as the backend (backend/.env): DATABASE_URL, TRACCAR_BASE_URL and
TRACCAR_TOKEN (or TRACCAR_EMAIL + TRACCAR_PASSWORD). Real trackers belong in a real organization,
never in the demo one, and need DEMO_MODE=false to show on the map.
"""
from __future__ import annotations

import argparse
import base64
import getpass
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `app` imports work from backend/


class TraccarAdminError(Exception):
    pass


class TraccarAdmin:
    """Minimal Traccar REST calls for device setup (standard library only)."""

    def __init__(self, base_url: str, token: str = "", email: str = "", password: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"
        elif email:
            basic = base64.b64encode(f"{email}:{password}".encode()).decode()
            self.headers["Authorization"] = f"Basic {basic}"
        else:
            raise TraccarAdminError("Set TRACCAR_TOKEN (or TRACCAR_EMAIL and TRACCAR_PASSWORD) in backend/.env")

    def _call(self, method: str, path: str, params: dict | None = None, body: dict | None = None):
        url = self.base_url + path + ("?" + urllib.parse.urlencode(params) if params else "")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers=self.headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:200]
            if e.code in (401, 403):
                raise TraccarAdminError("Traccar rejected the credentials (check TRACCAR_TOKEN)") from None
            raise TraccarAdminError(f"Traccar answered {e.code}: {detail}") from None
        except urllib.error.URLError as e:
            raise TraccarAdminError(f"Cannot reach Traccar at {self.base_url}: {e.reason}") from None

    def find_device(self, imei: str) -> dict | None:
        found = self._call("GET", "/devices", {"uniqueId": imei}) or []
        return next((d for d in found if d.get("uniqueId") == imei), None)

    def ensure_device(self, imei: str, name: str, model: str | None) -> tuple[dict, bool]:
        """Returns (device, created)."""
        existing = self.find_device(imei)
        if existing:
            return existing, False
        body = {"name": name, "uniqueId": imei}
        if model:
            body["model"] = model
        return self._call("POST", "/devices", body=body), True


def valid_imei(imei: str) -> bool:
    return bool(re.fullmatch(r"\d{15}", imei))


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Register a GPS tracker and link it to a vehicle.")
    p.add_argument("--org-slug", required=True, help="short id of the organization, e.g. intrafleet")
    p.add_argument("--org-name", help="organization name; creates the organization if it doesn't exist")
    p.add_argument("--admin-email", help="create this user as the organization's admin, if missing")
    p.add_argument("--imei", required=True, help="the tracker's 15-digit IMEI (on its label)")
    p.add_argument("--registration", required=True, help="vehicle number plate, e.g. 'ABC 1234'")
    p.add_argument("--name", help="vehicle name shown in the app, e.g. 'Isuzu Truck 1'")
    p.add_argument("--model", help="tracker model, e.g. FMC150, FMC650, FMC920 (shown in Traccar)")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    imei = args.imei.strip()
    if not valid_imei(imei):
        print(f"'{imei}' is not a 15-digit IMEI. It's on the tracker's label and in Teltonika Configurator.")
        return 2
    registration = " ".join(args.registration.split()).upper()
    slug = slugify(args.org_slug)

    # App imports here, so --help works without the backend's settings.
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.core.security import hash_password
    from app.db import SessionLocal, engine
    from app.models import Base, Membership, Organization, Role, User, Vehicle

    s = get_settings()
    try:
        traccar = TraccarAdmin(s.traccar_base_url, s.traccar_token, s.traccar_email, s.traccar_password)
    except TraccarAdminError as e:
        print(e)
        return 1

    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        # 1. organization
        org = db.scalar(select(Organization).where(Organization.slug == slug))
        if org is None:
            if not args.org_name:
                print(f"No organization '{slug}'. Add --org-name \"...\" to create it.")
                return 1
            org = Organization(name=args.org_name, slug=slug, is_demo=False)
            db.add(org)
            db.flush()
            print(f"Created organization {org.name} ({org.slug}).")
        elif org.is_demo:
            print(f"'{org.slug}' is the demo organization. Use a real one for real trackers.")
            return 1

        # 2. first admin
        if args.admin_email:
            email = args.admin_email.strip().lower()
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                pw = getpass.getpass(f"Password for {email} (min 10 characters): ")
                if len(pw) < 10 or pw != getpass.getpass("Repeat password: "):
                    print("Passwords must match and be at least 10 characters.")
                    return 1
                user = User(email=email, password_hash=hash_password(pw), full_name=email.split("@")[0])
                db.add(user)
                db.flush()
                print(f"Created user {email}.")
            other = db.scalars(select(Membership).where(Membership.user_id == user.id,
                                                        Membership.organization_id != org.id)).first()
            if other is not None:
                print(f"Note: {email} also belongs to another organization. Sign-in opens the first one, "
                      "so use a separate email for this organization if the map shows the wrong fleet.")
            if db.scalar(select(Membership).where(Membership.user_id == user.id,
                                                  Membership.organization_id == org.id)) is None:
                db.add(Membership(user_id=user.id, organization_id=org.id, role=Role.company_admin))
                print(f"{email} is now an admin of {org.name}.")

        # 3. Traccar device
        label = f"{registration} {args.name}".strip() if args.name else registration
        try:
            device, created = traccar.ensure_device(imei, label, args.model)
        except TraccarAdminError as e:
            db.rollback()
            print(e)
            return 1
        print(("Added" if created else "Found") + f" tracker {imei} in Traccar (device id {device['id']}).")

        # 4. vehicle
        linked = db.scalars(select(Vehicle).where(Vehicle.traccar_device_id == device["id"])).all()
        clash = next((v for v in linked if v.organization_id != org.id or v.registration != registration), None)
        if clash is not None:
            db.rollback()
            print(f"Tracker {imei} is already linked to vehicle {clash.registration}. Unlink that one first.")
            return 1
        vehicle = db.scalar(select(Vehicle).where(Vehicle.organization_id == org.id,
                                                  Vehicle.registration == registration))
        if vehicle is None:
            vehicle = Vehicle(organization_id=org.id, registration=registration, name=args.name,
                              traccar_device_id=device["id"])
            db.add(vehicle)
            print(f"Created vehicle {registration} linked to the tracker.")
        else:
            vehicle.traccar_device_id = device["id"]
            if args.name:
                vehicle.name = args.name
            print(f"Linked vehicle {registration} to the tracker.")
        db.commit()

    print("Done. Make sure DEMO_MODE=false, then sign in as this organization's admin to see it on the map.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
