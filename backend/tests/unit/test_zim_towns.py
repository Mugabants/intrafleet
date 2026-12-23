from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.models import Base, Organization, Zone
from scripts.add_zim_towns import TOWNS, add_towns


def test_adds_each_town_once_and_keeps_existing_zones():
    engine = create_engine("sqlite+pysqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db:
        org = Organization(name="A", slug="a"); db.add(org); db.flush()
        db.add(Zone(organization_id=org.id, name="Harare", center_lat=-17.8, center_lon=31.0, radius_km=20)); db.commit()
        added = add_towns(db, org.id)
        assert "Harare" not in added and "Bulawayo" in added
        assert add_towns(db, org.id) == []  # running again adds nothing
        names = db.scalars(select(Zone.name).where(Zone.organization_id == org.id)).all()
        assert len(names) == len(set(names)) == len(TOWNS)
        for name, lat, lon, km in TOWNS:  # all inside Zimbabwe, sensible sizes
            assert -22.5 <= lat <= -15.5 and 25 <= lon <= 33.1 and 1 <= km <= 25, name
