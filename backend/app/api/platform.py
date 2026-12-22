"""Intrafleet admin routes: clients, trackers and other admins. Every route here needs platform_admin()."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import Principal, audit, platform_admin
from app.core.security import create_access_token
from app.db import get_db
from app.models import Organization, Role

router = APIRouter(prefix="/platform", tags=["platform"])


# ---------- viewing the app as a client ----------
class ViewIn(BaseModel):
    organization_id: uuid.UUID | None  # null = back to the Admin area


@router.post("/view")
def view_as(body: ViewIn, p: Principal = Depends(platform_admin), db: Session = Depends(get_db)):
    """A new access token for the chosen client. The refresh cookie stays as it is; the browser passes the
    client id again when it refreshes."""
    if body.organization_id is not None:
        org = db.get(Organization, body.organization_id)
        if org is None or org.deleted_at is not None:
            raise HTTPException(404, "Client not found")
    audit(db, Principal(p.user_id, body.organization_id, Role.super_admin, as_admin=body.organization_id is not None),
          "admin_view_client" if body.organization_id else "admin_view_platform")
    db.commit()
    return {"access_token": create_access_token(p.user_id, body.organization_id, Role.super_admin.value),
            "refresh_token": "", "token_type": "bearer"}
