"""Authentication + tenancy dependencies. Every tenant route takes a `Principal` and MUST scope queries
with `principal.org_id`. Role is re-read from the DB membership on each request, so revoking a membership
takes effect immediately rather than when the JWT expires."""
from __future__ import annotations

import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db import get_db
from app.models import AuditLog, Membership, Organization, Role, User

bearer = HTTPBearer(auto_error=False)

ROLE_RANK = {Role.viewer: 1, Role.fleet_manager: 2, Role.company_admin: 3, Role.super_admin: 4}


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    org_id: uuid.UUID | None
    role: Role
    as_admin: bool = False  # an Intrafleet admin viewing the app as the client org_id


# A user with a temporary password can only see who they are and choose a new password.
PASSWORD_CHANGE_REQUIRED = "Password change required"
PASSWORD_CHANGE_PATHS = ("/auth/me", "/auth/change-password")
# An Intrafleet admin can see every client, so theirs is useless until two-step sign-in is set up.
TWO_STEP_REQUIRED = "Two-step set-up required"
TWO_STEP_PATHS = (*PASSWORD_CHANGE_PATHS, "/auth/two-step/setup", "/auth/two-step/confirm")


def get_principal(request: Request, creds: HTTPAuthorizationCredentials | None = Depends(bearer),
                  db: Session = Depends(get_db)) -> Principal:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        claims = decode_access_token(creds.credentials)
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, uuid.UUID(claims["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Inactive user")
    if user.must_change_password and not request.url.path.endswith(PASSWORD_CHANGE_PATHS):
        raise HTTPException(status.HTTP_403_FORBIDDEN, PASSWORD_CHANGE_REQUIRED)
    org_id = uuid.UUID(claims["org"]) if claims.get("org") else None
    if user.is_super_admin:
        if not user.mfa_secret and not request.url.path.endswith(TWO_STEP_PATHS):
            raise HTTPException(status.HTTP_403_FORBIDDEN, TWO_STEP_REQUIRED)
        if org_id is None:
            return Principal(user.id, None, Role.super_admin)
        org = db.get(Organization, org_id)
        if org is None or org.deleted_at is not None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No access to this organization")
        return Principal(user.id, org_id, Role.super_admin, as_admin=True)
    m = db.scalar(select(Membership).where(Membership.user_id == user.id, Membership.organization_id == org_id))
    if m is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No access to this organization")
    return Principal(user.id, org_id, m.role)


def require_role(minimum: Role):
    def dep(p: Principal = Depends(get_principal)) -> Principal:
        if ROLE_RANK[p.role] < ROLE_RANK[minimum]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")
        return p
    return dep


def platform_admin(p: Principal = Depends(get_principal)) -> Principal:
    """Intrafleet admins only (with or without a client selected)."""
    if p.role != Role.super_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Intrafleet admins only")
    return p


def tenant(minimum: Role = Role.viewer):
    """Tenant-scoped principal: org_id guaranteed non-null. Super admins must use /platform routes."""
    base = require_role(minimum)

    def dep(p: Principal = Depends(base)) -> Principal:
        if p.org_id is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Select an organization (use /platform routes)")
        return p
    return dep


def audit(db: Session, p: Principal | None, action: str, entity: str | None = None,
          entity_id: str | None = None, detail: dict | None = None) -> None:
    db.add(AuditLog(organization_id=p.org_id if p else None, user_id=p.user_id if p else None,
                    action=action, entity=entity, entity_id=entity_id,
                    detail={**(detail or {}), **({"as_admin": True} if p and p.as_admin else {})}))
