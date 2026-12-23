"""Add Zimbabwe's cities and towns as zones for one client, so vehicles can be told to stay inside them.
Centres are each town's middle; radii roughly cover the built-up area. Existing zones with the same name are kept.

    python -m scripts.add_zim_towns "Intrafleet Tech"
"""
from __future__ import annotations

import sys
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Organization, Zone

# name, centre latitude, centre longitude, radius km
TOWNS = [
    ("Harare", -17.8292, 31.0522, 20), ("Bulawayo", -20.1500, 28.5833, 15), ("Chitungwiza", -18.0127, 31.0756, 7),
    ("Mutare", -18.9707, 32.6709, 8), ("Gweru", -19.4500, 29.8167, 8), ("Kwekwe", -18.9281, 29.8149, 6),
    ("Kadoma", -18.3333, 29.9153, 5), ("Masvingo", -20.0744, 30.8328, 6), ("Chinhoyi", -17.3667, 30.2000, 5),
    ("Marondera", -18.1853, 31.5519, 5), ("Norton", -17.8833, 30.7000, 4), ("Chegutu", -18.1302, 30.1407, 4),
    ("Bindura", -17.3019, 31.3306, 4), ("Beitbridge", -22.2167, 30.0000, 4), ("Redcliff", -19.0333, 29.7833, 3),
    ("Victoria Falls", -17.9318, 25.8307, 5), ("Hwange", -18.3646, 26.4988, 4), ("Rusape", -18.5278, 32.1284, 3),
    ("Chiredzi", -21.0500, 31.6667, 4), ("Kariba", -16.5167, 28.8000, 6), ("Karoi", -16.8099, 29.6925, 3),
    ("Gwanda", -20.9333, 29.0000, 4), ("Zvishavane", -20.3267, 30.0665, 4), ("Shurugwi", -19.6700, 30.0000, 3),
    ("Chipinge", -20.1883, 32.6236, 3), ("Gokwe", -18.2048, 28.9349, 3), ("Epworth", -17.8900, 31.1475, 3),
    ("Ruwa", -17.8897, 31.2447, 4), ("Plumtree", -20.4833, 27.8167, 3), ("Lupane", -18.9315, 27.8070, 3),
    ("Mvurwi", -17.0333, 30.8500, 2), ("Shamva", -17.3167, 31.5667, 2),
]


def add_towns(db: Session, org_id: uuid.UUID) -> list[str]:
    """Adds the towns this client doesn't have a zone for yet; returns their names."""
    have = {n.lower() for n in db.scalars(select(Zone.name).where(Zone.organization_id == org_id,
                                                                  Zone.deleted_at.is_(None)))}
    added = []
    for name, lat, lon, km in TOWNS:
        if name.lower() not in have:
            db.add(Zone(organization_id=org_id, name=name, center_lat=lat, center_lon=lon, radius_km=km))
            added.append(name)
    if added:
        db.add(AuditLog(organization_id=org_id, user_id=None, action="zone_create", entity="zone", entity_id="towns",
                        detail={"added": len(added), "by": "Zimbabwe towns script"}))
    db.commit()
    return added


def main(argv: list[str]) -> int:
    from app.db import SessionLocal
    if len(argv) != 1:
        print(__doc__); return 2
    with SessionLocal() as db:
        org = db.scalar(select(Organization).where(Organization.name == argv[0]))
        if org is None:
            print(f"No client called {argv[0]!r}"); return 1
        added = add_towns(db, org.id)
        print(f"Added {len(added)} zones: {', '.join(added) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
