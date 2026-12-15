from app.db import engine, SessionLocal
from app.models import Base, Organization, User, Membership, Role
from app.core.security import hash_password

Base.metadata.create_all(engine)
with SessionLocal() as db:
    org = Organization(name="Demo Co", slug="demo", is_demo=True)
    db.add(org); db.flush()
    u = User(email="admin@demo.test", password_hash=hash_password("ChangeMe-12345"), full_name="Demo Admin")
    db.add(u); db.flush()
    db.add(Membership(user_id=u.id, organization_id=org.id, role=Role.company_admin))
    db.commit()
print("seeded")