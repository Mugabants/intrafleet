"""Auth, vehicles, live fleet, fuel. All tenant routes scope by principal.org_id."""
from __future__ import annotations

import asyncio
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics import engine as an
from app.api.deps import Principal, audit, get_principal, tenant
from app.api.engine import engine_view, refuse_while_cut, settle
from app.api.records import _bump_odometer, add_vehicle, check_fuel_refs, close_assignment, to_utc
from app.core.security import create_access_token, hash_password, hash_refresh, login_throttle, verify_password
from app.core.sessions import end_all_sessions, end_copied_session, family_of, start_session, use_token
from app.core.config import get_settings
from app.core import password_reset, two_step
from app.core.text import Litres, Money, OdometerKm, PricePerLitre, Registration
from app.db import get_db
from app.invite_mail import send_code
from app.models import (FuelSource, FuelTransaction, Membership, Organization, RefreshToken, Role, User, Vehicle,
                        VehicleRoad)
from app.places.lookup import load_places
from app.roads.last_road import road_text
from app.roads.lookup import load_roads
from app.roads.runner import last_road
from app.traccar.client import TraccarClient, TraccarError
from app.traccar.normalise import (TRAVEL_WINDOW, NormPosition, classify_status, needs_travel_check,
                                   normalise_position, parse_ts, trail_points, travelled_m)

router = APIRouter()

# ---------- refresh-token cookie ----------
# The browser keeps the refresh token in an httpOnly cookie (JavaScript cannot read it) scoped to the
# auth routes, so a reload can restore the session via /auth/refresh without storing tokens in localStorage.
REFRESH_COOKIE = "if_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, raw: str) -> None:
    s = get_settings()
    response.set_cookie(
        REFRESH_COOKIE, raw,
        max_age=s.refresh_token_days * 86_400,
        httponly=True,
        secure=s.environment == "production",  # dev runs on plain http://localhost
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)

# ---------- auth ----------
TOO_MANY_ATTEMPTS = "Too many attempts. Try again later."
CODE_REQUIRED = "Two-step code required"  # the website then shows the code field


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    organization_id: uuid.UUID | None = None
    code: str | None = Field(default=None, max_length=40)  # Intrafleet admins: from their app or an email, or a recovery code


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


def _check_code(db: Session, user: User, address: str, body: LoginIn) -> None:
    """The second step, after the right password. A wrong code counts as a failed sign-in and has its own limit too."""
    if not body.code:
        login_throttle.password_ok(address, body.email)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, CODE_REQUIRED)
    if not login_throttle.code_attempt(address, body.email):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_ATTEMPTS)
    how = two_step.use_code(db, user, body.code) or ("email" if two_step.use_email_code(db, user, body.code, "sign in") else None)
    who = Principal(user.id, None, Role.super_admin)
    if how is None:
        audit(db, who, "two_step_wrong_code")
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "That code is wrong or already used. Enter the next one.")
    login_throttle.code_ok(address, body.email)
    if how != "email":
        user.password_by_link = False  # it's really them, so codes may come by email again
    if how != "app":
        audit(db, who, f"two_step_{how}_code_used")


def _right_password(db: Session, address: str, email: str, password: str) -> User:
    """The first step of signing in, with its limits."""
    if not login_throttle.sign_in_attempt(address, email):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_ATTEMPTS)
    user = db.scalar(select(User).where(func.lower(User.email) == email.lower()))
    # unknown user, switched-off account and wrong password: same error, same time
    if not verify_password(password, user.password_hash if user is not None and user.is_active else None):
        audit(db, None, "login_failed", detail={"email_hash_hint": email[:1] + "***"})
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return user


class EmailCodeIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


@router.post("/auth/login/email-code", status_code=204, tags=["auth"])
def email_code(body: EmailCodeIn, request: Request, db: Session = Depends(get_db)):
    """Email a sign-in code to an Intrafleet admin who can't open their app. It takes the right password first."""
    address = request.client.host if request.client else "?"
    user = _right_password(db, address, body.email, body.password)
    login_throttle.password_ok(address, body.email)
    if not (user.is_super_admin and user.mfa_secret):
        raise HTTPException(409, "This account doesn't use sign-in codes")
    email_a_code(db, user, "sign in")


def email_a_code(db: Session, user: User, purpose: two_step.Purpose) -> None:
    """Whoever asked must have given the right password first."""
    if user.password_by_link:
        raise HTTPException(409, "Your password was just reset by email, so this code can't come by email too. "
                                 "Use your authenticator app or a recovery code, or ask another Intrafleet admin.")
    if not login_throttle.attempt([(f"email-code:{user.id}", 5, 3600)]):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_ATTEMPTS)
    code = two_step.new_email_code(db, user, purpose)
    audit(db, Principal(user.id, None, Role.super_admin), "two_step_email_code_sent")
    to, name = user.email, user.full_name
    db.commit()  # before the email, so the code in it always works
    if send_code(email=to, name=name, code=code, minutes=two_step.EMAIL_CODE_MINUTES, change=purpose == "change") != "sent":
        raise HTTPException(503, "The email couldn't be sent. Try again in a few minutes, or use a recovery code.")


@router.post("/auth/login", response_model=TokenOut, tags=["auth"])
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    address = request.client.host if request.client else "?"
    user = _right_password(db, address, body.email, body.password)
    if user.is_super_admin and user.mfa_secret:
        _check_code(db, user, address, body)
    login_throttle.sign_in_ok(address, body.email)
    org_id, role = None, Role.super_admin
    if not user.is_super_admin:
        q = select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at)
        if body.organization_id:
            q = q.where(Membership.organization_id == body.organization_id)
        m = db.scalars(q).first()
        if m is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No organization membership")
        org_id, role = m.organization_id, m.role
    raw = start_session(db, user.id)
    audit(db, Principal(user.id, org_id, role), "login")
    db.commit()
    _set_refresh_cookie(response, raw)
    return TokenOut(access_token=create_access_token(user.id, org_id, role.value), refresh_token=raw)


class RefreshIn(BaseModel):
    # Browsers send the token as the httpOnly cookie; API clients may still send it in the body.
    refresh_token: str | None = None
    # which client to continue in: an Intrafleet admin's viewed client, or one of a user's memberships
    organization_id: uuid.UUID | None = None


@router.post("/auth/refresh", response_model=TokenOut, tags=["auth"])
def refresh(request: Request, response: Response, body: RefreshIn | None = None, db: Session = Depends(get_db)):
    raw_in = (body.refresh_token if body else None) or request.cookies.get(REFRESH_COOKIE)
    if not raw_in:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    rt = use_token(db, raw_in)  # each refresh token is single-use
    if rt is None:
        owner = end_copied_session(db, raw_in)
        if owner:
            audit(db, None, "session_ended_copied_token", "user", str(owner))
            db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    user = db.get(User, rt.user_id)
    if not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Inactive user")
    want = body.organization_id if body else None
    org_id, role = None, Role.super_admin
    if user.is_super_admin:
        org = db.get(Organization, want) if want else None
        org_id = org.id if org is not None and org.deleted_at is None else None
    else:
        q = select(Membership).where(Membership.user_id == user.id).order_by(Membership.created_at)
        m = (db.scalars(q.where(Membership.organization_id == want)).first() if want else None) or db.scalars(q).first()
        if m is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No organization membership")
        org_id, role = m.organization_id, m.role
    raw = start_session(db, user.id, family_of(rt))
    db.commit()
    _set_refresh_cookie(response, raw)
    return TokenOut(access_token=create_access_token(user.id, org_id, role.value), refresh_token=raw)


@router.post("/auth/logout", status_code=204, tags=["auth"])
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    """Revoke the refresh token held in the cookie (if any) and clear the cookie."""
    raw_in = request.cookies.get(REFRESH_COOKIE)
    if raw_in:
        rt = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_refresh(raw_in)))
        if rt is not None and not rt.revoked:
            rt.revoked = True
            db.commit()
    _clear_refresh_cookie(response)


# ---------- vehicles ----------
NO_TRACKER_LINKING = "Only Intrafleet admins can link trackers"

class VehicleIn(BaseModel):
    registration: Registration
    name: str | None = Field(default=None, max_length=120)
    make: str | None = Field(default=None, max_length=60)
    model: str | None = Field(default=None, max_length=60)
    year: int | None = Field(default=None, ge=1950, le=2100)
    category: str | None = Field(default=None, max_length=40)
    fuel_type: str | None = Field(default=None, max_length=20)
    tank_capacity_l: float | None = Field(default=None, gt=0, le=100_000)
    baseline_l_per_100km: float | None = Field(default=None, gt=0, le=1000)
    traccar_device_id: int | None = None
    vin: str | None = Field(default=None, max_length=32)
    odometer_km: OdometerKm | None = None
    group_name: str | None = Field(default=None, max_length=80)
    insurance_expiry: date | None = None
    licence_expiry: date | None = None


class VehicleOut(BaseModel):
    """What is on file, without the limits on what may be typed in: an old record must never stop the list loading."""
    registration: str
    name: str | None = None
    make: str | None = None
    model: str | None = None
    year: int | None = None
    category: str | None = None
    fuel_type: str | None = None
    tank_capacity_l: float | None = None
    baseline_l_per_100km: float | None = None
    traccar_device_id: int | None = None
    vin: str | None = None
    odometer_km: float | None = None
    group_name: str | None = None
    insurance_expiry: date | None = None
    licence_expiry: date | None = None
    id: uuid.UUID
    status: str
    speed_limit_kmh: float | None = None
    alert_emails: list[str] = []
    zone_ids: list[str] = []
    sms_number: str | None = None
    tracker_sms_status: str | None = None
    tracker_sms_at: datetime | None = None

    @field_validator("alert_emails", mode="before")
    @classmethod
    def _none_is_empty(cls, v):  # vehicles from before speed alerts have NULL here
        return v or []
    assigned_driver_id: uuid.UUID | None = None
    model_config = {"from_attributes": True}


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=10, max_length=256)


@router.post("/auth/change-password", status_code=204, tags=["auth"])
def change_password(body: PasswordChangeIn, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Choose a new password. Required before anything else for accounts given a temporary password."""
    user = db.get(User, p.user_id)
    s = get_settings()
    guess_limit = [(f"change:{p.user_id}", s.login_max_attempts, s.login_window_seconds)]
    if not login_throttle.attempt(guess_limit):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, TOO_MANY_ATTEMPTS)
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is wrong")
    login_throttle.take_back(guess_limit)
    if body.new_password == body.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose a password different from the current one")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    password_reset.cancel_links(db, user.id)
    end_all_sessions(db, user.id)  # whoever knew the old password is signed out; this browser gets a new session
    raw = start_session(db, user.id)
    audit(db, p, "password_change", "user", str(user.id))
    db.commit()
    response = Response(status_code=204)
    _set_refresh_cookie(response, raw)
    return response


@router.get("/auth/me", tags=["auth"])
def me(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    """Who is signed in, and for which organization (for the app's sidebar)."""
    user = db.get(User, p.user_id)
    org = db.get(Organization, p.org_id) if p.org_id else None
    return {
        "email": user.email if user else None,
        "full_name": user.full_name if user else None,
        "role": p.role.value if p.role else None,
        "organization": org.name if org else None,
        "currency": org.currency if org else None,
        "is_demo": bool(org and org.is_demo),
        "is_platform_admin": p.role == Role.super_admin,
        "must_change_password": bool(user and user.must_change_password),
        "two_step": "off" if p.role != Role.super_admin else "on" if user.mfa_secret else "needed",
        "viewing_client": {"id": str(org.id), "name": org.name} if org and p.as_admin else None,
    }


@router.get("/vehicles", response_model=list[VehicleOut], tags=["vehicles"])
def list_vehicles(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), p: Principal = Depends(tenant()),
                  db: Session = Depends(get_db)):
    q = (select(Vehicle).where(Vehicle.organization_id == p.org_id, Vehicle.deleted_at.is_(None))
         .order_by(Vehicle.registration).limit(min(limit, 200)).offset(offset))
    return db.scalars(q).all()


@router.post("/vehicles", response_model=VehicleOut, status_code=201, tags=["vehicles"])
def create_vehicle(body: VehicleIn, p: Principal = Depends(tenant(Role.company_admin)), db: Session = Depends(get_db)):
    if body.traccar_device_id is not None:
        # tracker ids are small sequential numbers: only Intrafleet admins link them (Admin > Trackers)
        raise HTTPException(status.HTTP_403_FORBIDDEN, NO_TRACKER_LINKING)
    v, restored = add_vehicle(db, p.org_id, body.model_dump())
    audit(db, p, "vehicle_restore" if restored else "vehicle_create", "vehicle", str(v.id))
    db.commit()
    db.refresh(v)
    return v


@router.delete("/vehicles/{vehicle_id}", status_code=204, tags=["vehicles"])
def deactivate_vehicle(vehicle_id: uuid.UUID, p: Principal = Depends(tenant(Role.company_admin)), db: Session = Depends(get_db)):
    v = db.scalar(select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.organization_id == p.org_id))
    if v is None:  # 404 (not 403) for other tenants' ids: no existence leak
        raise HTTPException(404, "Vehicle not found")
    refuse_while_cut(db, v)
    close_assignment(db, v)  # the driver is free for another vehicle
    freed = v.traccar_device_id  # and the tracker goes back to Intrafleet's unassigned list
    v.deleted_at, v.status = datetime.now(timezone.utc), "inactive"
    v.traccar_device_id, v.tracker_assigned_at, v.engine_cutoff_fitted = None, None, False
    audit(db, p, "vehicle_deactivate", "vehicle", str(v.id), {"freed_device": freed} if freed else None)
    db.commit()


# ---------- live fleet ----------
def _since(v: Vehicle, start: datetime) -> datetime:
    """History for a vehicle starts no earlier than when it got its tracker."""
    at = v.tracker_assigned_at
    if at is None:
        return start
    return max(start, at if at.tzinfo else at.replace(tzinfo=timezone.utc))


async def _recent_travel(client: TraccarClient, pos: NormPosition, since: datetime) -> float | None:
    """Metres covered just before the latest fix; None (judge by speed alone) if Traccar can't say."""
    try:
        rows = await client.position_history(pos.device_id, max(pos.fix_time - TRAVEL_WINDOW, since),
                                             pos.fix_time + timedelta(seconds=1))
    except TraccarError:
        return None
    return travelled_m(pos, [x for x in map(normalise_position, rows) if x])


def _road(v: Vehicle, pos: NormPosition | None, state: str, row: VehicleRoad | None) -> str | None:
    """While moving, the road it is on. Otherwise the last one it drove on (see app.roads)."""
    if pos is None:
        return None
    roads = load_roads()
    if state == "moving":
        m = roads.match(pos.lat, pos.lon, pos.course)
        if m is not None and m.name and m.along:  # not a street it is only crossing
            return m.name
    text = road_text(last_road(row, v), pos.lat, pos.lon, roads)
    return text or ("Unnamed road" if state == "moving" and roads.covers(pos.lat, pos.lon) else None)


@router.get("/fleet/live", tags=["fleet"])
async def fleet_live(p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    """Live status ONLY for this org's vehicles. Device ids come from our DB, never from the request."""
    vehicles = db.scalars(select(Vehicle).where(
        Vehicle.organization_id == p.org_id, Vehicle.deleted_at.is_(None),
        Vehicle.traccar_device_id.is_not(None))).all()
    if get_settings().demo_mode:
        from app.demo import simulate_live  # SIMULATED data, each record flagged is_demo
        all_v = db.scalars(select(Vehicle).where(Vehicle.organization_id == p.org_id,
                                                 Vehicle.deleted_at.is_(None)).order_by(Vehicle.registration)).all()
        return simulate_live(all_v)
    ids = [v.traccar_device_id for v in vehicles]
    since = {v.traccar_device_id: _since(v, datetime.min.replace(tzinfo=timezone.utc)) for v in vehicles}
    client = TraccarClient()
    try:
        devices = {d["id"]: d for d in await client.devices() if d["id"] in ids}
        # a fix from before the vehicle got its tracker belongs to whoever had the tracker then
        positions = {x.device_id: x for x in (normalise_position(r) for r in await client.positions(ids))
                     if x and x.device_id in since and x.fix_time is not None and x.fix_time >= since[x.device_id]}
        slow = [x for x in positions.values() if needs_travel_check(x)]
        travelled = dict(zip([x.device_id for x in slow],
                             await asyncio.gather(*(_recent_travel(client, x, since[x.device_id]) for x in slow))))
        await settle(db, client, vehicles)
    except TraccarError as e:
        raise HTTPException(502, str(e))
    finally:
        await client.aclose()
    saved = {r.vehicle_id: r for r in db.scalars(select(VehicleRoad).where(VehicleRoad.vehicle_id.in_([v.id for v in vehicles])))}
    out = []
    for v in vehicles:
        d, pos = devices.get(v.traccar_device_id), positions.get(v.traccar_device_id)
        last_update = parse_ts((d or {}).get("lastUpdate"))
        if last_update is not None and last_update < since[v.traccar_device_id]:
            last_update = None  # reported for whoever had the tracker before
        state = classify_status(d.get("status") if d else None, pos, bool(d and d.get("disabled")),
                                travelled.get(v.traccar_device_id),
                                datetime.now(timezone.utc) - last_update if last_update else None)
        speed = pos.speed_kmh if pos else None
        if speed is not None and state in ("parked", "idling"):
            speed = 0.0  # GPS jitter, not movement
        out.append({
            "vehicle_id": str(v.id), "registration": v.registration, "name": v.name,
            "status": state,
            "connectivity": (d or {}).get("status", "unknown"),  # from Traccar status, not fix time
            "last_device_update": last_update.isoformat() if last_update else None,
            "lat": pos.lat if pos else None, "lon": pos.lon if pos else None,
            # Traccar fills `address` only when reverse geocoding is enabled on the server; it is passed on as-is.
            "road": _road(v, pos, state, saved.get(v.id)),
            "area": load_places().text(pos.lat, pos.lon) if pos else None, "address": pos.address if pos else None,
            "speed_kmh": speed, "course": pos.course if pos else None,
            "ignition": pos.ignition if pos else None,  # None = not reported by device
            "battery_level": pos.battery_level if pos else None,
            "last_fix": pos.fix_time.isoformat() if pos and pos.fix_time else None,
            "engine": engine_view(db, v),  # None = no relay fitted
            "is_demo": False,
        })
    return out


@router.get("/fleet/trails", tags=["fleet"])
async def fleet_trails(minutes: int = Query(30, ge=1, le=180), p: Principal = Depends(tenant()),
                       db: Session = Depends(get_db)) -> dict[str, list[list[float]]]:
    """Recent path of this org's vehicles: vehicle_id -> [lon, lat] points. Empty in demo mode."""
    if get_settings().demo_mode:
        return {}
    vehicles = db.scalars(select(Vehicle).where(Vehicle.organization_id == p.org_id, Vehicle.deleted_at.is_(None),
                                                Vehicle.traccar_device_id.is_not(None))).all()
    by_device = {v.traccar_device_id: str(v.id) for v in vehicles}
    now = datetime.now(timezone.utc)
    since = {v.traccar_device_id: _since(v, now - timedelta(minutes=minutes)) for v in vehicles}
    # Traccar keeps to the time window; this drops anything from before a vehicle got its tracker
    assigned = {v.traccar_device_id: _since(v, datetime.min.replace(tzinfo=timezone.utc)) for v in vehicles}
    if not since:
        return {}
    client = TraccarClient()
    try:
        rows = await client.route(list(by_device), min(since.values()), now + timedelta(minutes=1))
    except TraccarError as e:
        raise HTTPException(502, str(e))
    finally:
        await client.aclose()
    history: dict[int, list[NormPosition]] = {}
    for x in map(normalise_position, rows):
        if x and x.device_id in by_device and x.fix_time is not None and x.fix_time >= assigned[x.device_id]:
            history.setdefault(x.device_id, []).append(x)
    return {by_device[dev]: trail_points(points) for dev, points in history.items()}


# ---------- fuel ----------
class FuelIn(BaseModel):
    vehicle_id: uuid.UUID
    driver_id: uuid.UUID | None = None
    occurred_at: datetime
    litres: Litres
    price_per_litre: PricePerLitre | None = None
    total_cost: Money | None = None
    currency: str = Field(min_length=3, max_length=3)
    station: str | None = Field(default=None, max_length=120)
    odometer_km: OdometerKm | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("occurred_at")
    @classmethod
    def _utc(cls, v: datetime | None) -> datetime | None:
        return to_utc(v)


@router.post("/fuel", status_code=201, tags=["fuel"])
def add_fuel(body: FuelIn, p: Principal = Depends(tenant(Role.fleet_manager)), db: Session = Depends(get_db)):
    v = db.scalar(select(Vehicle).where(Vehicle.id == body.vehicle_id, Vehicle.organization_id == p.org_id))
    if v is None:
        raise HTTPException(404, "Vehicle not found")
    check_fuel_refs(db, p, None, body.driver_id)  # a driver from another organization is "not found"
    cost = body.total_cost
    if cost is None and body.price_per_litre is not None:
        cost = round(body.litres * body.price_per_litre, 2)  # derived from the user's own inputs, no FX involved
    data = body.model_dump(exclude={"total_cost"})
    data["currency"] = data["currency"].upper()
    tx = FuelTransaction(organization_id=p.org_id, total_cost=cost, source=FuelSource.purchased, **data)
    db.add(tx)
    db.flush()
    _bump_odometer(v, body.odometer_km)
    audit(db, p, "fuel_create", "fuel_transaction", str(tx.id))
    db.commit()
    return {"id": str(tx.id), "source": "purchased", "total_cost": cost, "currency": tx.currency}


@router.get("/fuel/summary", tags=["fuel"])
def fuel_summary(start: datetime, end: datetime, p: Principal = Depends(tenant()), db: Session = Depends(get_db)):
    """Per-currency totals. Currencies are never summed together and no FX rate is invented."""
    rows = db.execute(select(FuelTransaction.currency, func.sum(FuelTransaction.litres),
                             func.sum(FuelTransaction.total_cost), func.count())
                      .where(FuelTransaction.organization_id == p.org_id,
                             FuelTransaction.occurred_at >= start, FuelTransaction.occurred_at < end)
                      .group_by(FuelTransaction.currency)).all()
    return {"source": "purchased", "by_currency": [
        {"currency": c, "litres": float(l or 0), "cost": float(t) if t is not None else None, "refuels": n}
        for c, l, t, n in rows]}
