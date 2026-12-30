"""Core relational schema. Every tenant-owned table has organization_id (indexed).
High-volume GPS history is NOT stored here; Traccar owns it."""
from __future__ import annotations

import enum
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import (JSON, Boolean, false, Float, Date, DateTime, Enum, ForeignKey, Index, Integer, Numeric, String, Text,
                        UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Role(str, enum.Enum):
    super_admin = "super_admin"
    company_admin = "company_admin"
    fleet_manager = "fleet_manager"
    viewer = "viewer"


class FuelSource(str, enum.Enum):
    measured = "measured"
    estimated = "estimated"
    purchased = "purchased"


class UUIDPk:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)


class Stamped:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Plan(UUIDPk, Stamped, Base):
    __tablename__ = "subscription_plans"
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    vehicle_limit: Mapped[int] = mapped_column(Integer)
    user_limit: Mapped[int] = mapped_column(Integer)
    features: Mapped[list] = mapped_column(JSON, default=list)  # e.g. ["fuel","driver_analytics","alerts"]
    price_amount: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)  # editable, never hardcoded
    price_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Organization(UUIDPk, Stamped, Base):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(String(160))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    timezone: Mapped[str] = mapped_column(String(64), default="Africa/Harare")
    currency: Mapped[str] = mapped_column(String(3), default="USD")  # USD, ZWG, ...
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Subscription(UUIDPk, Stamped, Base):
    __tablename__ = "subscriptions"
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subscription_plans.id"))
    status: Mapped[str] = mapped_column(String(20), default="trial")  # trial|active|past_due|cancelled
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    plan: Mapped[Plan] = relationship()


class User(UUIDPk, Stamped, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(160))
    is_super_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # set when an account gets a temporary password; the app is blocked until they choose their own
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # two-step sign-in (core/two_step.py): on when mfa_secret is set
    mfa_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mfa_pending_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)  # shown, not confirmed yet
    mfa_last_step: Mapped[int | None] = mapped_column(Integer, nullable=True)  # the last code used, so none works twice
    # the password was chosen through an emailed link, and no app or recovery code was used since (core/two_step.py)
    password_by_link: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class PasswordReset(UUIDPk, Stamped, Base):
    """A one-time link for choosing a new password. Only a hash of the token is stored; the row goes when it's used."""
    __tablename__ = "password_resets"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RecoveryCode(UUIDPk, Stamped, Base):
    """A one-time code for signing in without the phone. Deleted when used."""
    __tablename__ = "recovery_codes"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)


class EmailCode(UUIDPk, Stamped, Base):
    """A sign-in code sent by email. One per person: a new one replaces it, and it is deleted when used."""
    __tablename__ = "email_codes"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Membership(UUIDPk, Stamped, Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "organization_id"),)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    role: Mapped[Role] = mapped_column(Enum(Role, name="role"))


class RefreshToken(UUIDPk, Stamped, Base):
    __tablename__ = "refresh_tokens"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    # the sign-in this token descends from (see core/sessions.py); empty on tokens from before that existed
    family: Mapped[uuid.UUID | None] = mapped_column(nullable=True)


class Driver(UUIDPk, Stamped, Base):
    __tablename__ = "drivers"
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    licence_number: Mapped[str | None] = mapped_column(String(60), nullable=True)
    licence_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    employment_status: Mapped[str] = mapped_column(String(20), default="active")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Vehicle(UUIDPk, Stamped, Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        UniqueConstraint("organization_id", "registration"),
        # a Traccar device may back only one vehicle platform-wide: prevents cross-tenant device claiming
        UniqueConstraint("traccar_device_id"),
        Index("ix_vehicles_org_status", "organization_id", "status"),
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    registration: Mapped[str] = mapped_column(String(32))
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    make: Mapped[str | None] = mapped_column(String(60), nullable=True)
    model: Mapped[str | None] = mapped_column(String(60), nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    category: Mapped[str | None] = mapped_column(String(40), nullable=True)
    vin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    fuel_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tank_capacity_l: Mapped[float | None] = mapped_column(Numeric(8, 2), nullable=True)
    baseline_l_per_100km: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    traccar_device_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    odometer_km: Mapped[float | None] = mapped_column(Numeric(10, 1), nullable=True)
    insurance_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    licence_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    assigned_driver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)
    # when the current tracker was put on this vehicle: history from before it belongs to whoever had it then
    tracker_assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active")
    group_name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # speed alerts: None = off; who gets the email for this vehicle
    speed_limit_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    alert_emails: Mapped[list] = mapped_column(JSON, default=list)
    sms_number: Mapped[str | None] = mapped_column(String(20), nullable=True)  # the tracker texts this number
    tracker_sms_status: Mapped[str | None] = mapped_column(String(20), nullable=True)  # sent|queued|failed|no_tracker
    tracker_sms_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # a relay on the tracker can stop the engine. Set by Intrafleet admins once it is wired and tested (api/engine.py)
    engine_cutoff_fitted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    zone_links: Mapped[list["VehicleZone"]] = relationship(lazy="selectin", viewonly=True)

    @property
    def zone_ids(self) -> list[str]:
        """Zones this vehicle must stay inside."""
        return sorted(str(link.zone_id) for link in self.zone_links)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FuelTransaction(UUIDPk, Stamped, Base):
    __tablename__ = "fuel_transactions"
    __table_args__ = (Index("ix_fuel_org_vehicle_time", "organization_id", "vehicle_id", "occurred_at"),)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    driver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # UTC
    litres: Mapped[float] = mapped_column(Numeric(10, 2))
    price_per_litre: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    total_cost: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3))
    station: Mapped[str | None] = mapped_column(String(120), nullable=True)
    odometer_km: Mapped[float | None] = mapped_column(Numeric(10, 1), nullable=True)
    receipt_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[FuelSource] = mapped_column(Enum(FuelSource, name="fuel_source"), default=FuelSource.purchased)


class Alert(UUIDPk, Stamped, Base):
    __tablename__ = "alerts"
    __table_args__ = (Index("ix_alert_org_status", "organization_id", "status", "created_at"),
                      Index("ix_alert_dedupe", "organization_id", "dedupe_key"))
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(40))
    severity: Mapped[str] = mapped_column(String(10))  # info|warning|critical
    description: Mapped[str] = mapped_column(Text)
    dedupe_key: Mapped[str] = mapped_column(String(120))  # throttles floods: same key within cooldown => no new alert
    status: Mapped[str] = mapped_column(String(15), default="open")  # open|acknowledged|resolved
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # speeding alerts
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    top_speed_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    limit_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    email_status: Mapped[str | None] = mapped_column(String(20), nullable=True)  # sent|not_configured|no_recipients|failed
    zone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("zones.id"), nullable=True)  # zone alerts only
    place: Mapped[str | None] = mapped_column(String(160), nullable=True)  # zone and town alerts: where it was, in words


class SpeedWatch(Base):
    """Where the speed check got to for one vehicle, so a restart never repeats an alert or email."""
    __tablename__ = "speed_watch"
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    checked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    over_streak: Mapped[int] = mapped_column(Integer, default=0)
    open_alert_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("alerts.id"), nullable=True)
    last_ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Zone(UUIDPk, Stamped, Base):
    """A named circle a client's vehicles can be told to stay inside."""
    __tablename__ = "zones"
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    center_lat: Mapped[float] = mapped_column(Float)
    center_lon: Mapped[float] = mapped_column(Float)
    radius_km: Mapped[float] = mapped_column(Float)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VehicleZone(Base):
    """A vehicle must stay inside this zone. Rows go when the zone is deleted or unassigned."""
    __tablename__ = "vehicle_zones"
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    zone_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("zones.id"), primary_key=True)


class ZoneWatch(Base):
    """Where the zone check got to for one vehicle and zone, so a restart never repeats an alert or email."""
    __tablename__ = "zone_watch"
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    zone_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("zones.id"), primary_key=True)
    inside: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    pending: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    streak: Mapped[int] = mapped_column(Integer, default=0)
    checked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TownWatch(Base):
    """Which town a vehicle outside its zones was last in (see app.alerts.towns), so no town is told twice."""
    __tablename__ = "town_watch"
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    current: Mapped[str | None] = mapped_column(String(120), nullable=True)
    pending: Mapped[str | None] = mapped_column(String(120), nullable=True)
    streak: Mapped[int] = mapped_column(Integer, default=0)
    seen: Mapped[dict] = mapped_column(JSON, default=dict)  # town: when it was last there
    checked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(UUIDPk, Stamped, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_org_time", "organization_id", "created_at"),)
    organization_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str | None] = mapped_column(String(60), nullable=True)
    entity_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)  # never put secrets here


class EngineCommand(UUIDPk, Stamped, Base):
    """Every time someone cut off an engine or turned it back on, and what the tracker answered."""
    __tablename__ = "engine_commands"
    __table_args__ = (Index("ix_engine_vehicle_time", "vehicle_id", "created_at"),)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    device_id: Mapped[int] = mapped_column(Integer)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(10))  # cut|restore
    status: Mapped[str] = mapped_column(String(10))  # sent|queued|confirmed|refused
    problem: Mapped[str | None] = mapped_column(String(200), nullable=True)  # why it was refused
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DriverAssignment(UUIDPk, Stamped, Base):
    """History of which driver had which vehicle. The open row (ended_at NULL) matches Vehicle.assigned_driver_id."""
    __tablename__ = "driver_assignments"
    __table_args__ = (Index("ix_assign_org_vehicle", "organization_id", "vehicle_id", "started_at"),)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    driver_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("drivers.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class VehicleDay(UUIDPk, Base):
    """What one vehicle did on one day (in the client's time zone) under one driver, worked out from its tracker.
    A day shared by two drivers has a row each. Written by app.usage.runner."""
    __tablename__ = "vehicle_days"
    __table_args__ = (Index("ix_vehicle_days_org_day", "organization_id", "day"),
                      Index("ix_vehicle_days_vehicle_day", "vehicle_id", "day"))
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    driver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)  # None = nobody assigned
    device_id: Mapped[int] = mapped_column(Integer)  # the tracker it came from, so a new tracker adds to the day
    day: Mapped[date] = mapped_column(Date)
    distance_km: Mapped[float] = mapped_column(Float)
    timed_km: Mapped[float] = mapped_column(Float)  # the part with a known driving time: average speed uses this
    moving_seconds: Mapped[float] = mapped_column(Float)
    top_speed_kmh: Mapped[float | None] = mapped_column(Float, nullable=True)
    top_speed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UsageWatch(Base):
    """How far the daily figures got for one vehicle."""
    __tablename__ = "usage_watch"
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    device_id: Mapped[int] = mapped_column(Integer)
    settled_until: Mapped[date] = mapped_column(Date)  # days before this one are final
    rechecked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VehicleRoad(Base):
    """The last road each vehicle drove on, kept while it is parked. Written by app.roads.runner."""
    __tablename__ = "vehicle_roads"
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"), primary_key=True)
    device_id: Mapped[int] = mapped_column(Integer)  # a new tracker starts afresh
    name: Mapped[str | None] = mapped_column(String(80), nullable=True)  # None = not driven on a named road yet
    at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # when it was last on it
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    left_it: Mapped[bool] = mapped_column(Boolean, default=False)  # it then drove on along a road without a name
    seen_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MaintenanceRecord(UUIDPk, Stamped, Base):
    __tablename__ = "maintenance_records"
    __table_args__ = (Index("ix_maint_org_vehicle_date", "organization_id", "vehicle_id", "performed_on"),)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    kind: Mapped[str] = mapped_column(String(20))  # service|repair|tyres|inspection|other
    status: Mapped[str] = mapped_column(String(20), default="completed")  # scheduled|in_workshop|completed
    description: Mapped[str] = mapped_column(Text)
    performed_on: Mapped[date] = mapped_column(Date)  # planned date when scheduled
    odometer_km: Mapped[float | None] = mapped_column(Numeric(10, 1), nullable=True)
    cost: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    workshop: Mapped[str | None] = mapped_column(String(120), nullable=True)
    next_due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_due_km: Mapped[float | None] = mapped_column(Numeric(10, 1), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Expense(UUIDPk, Stamped, Base):
    """Running costs other than fuel and maintenance (tolls, insurance, licensing, fines...)."""
    __tablename__ = "expenses"
    __table_args__ = (Index("ix_expense_org_date", "organization_id", "incurred_on"),)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    vehicle_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("vehicles.id"), nullable=True)
    category: Mapped[str] = mapped_column(String(20))
    amount: Mapped[float] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3))
    incurred_on: Mapped[date] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class Trip(UUIDPk, Stamped, Base):
    """A planned or driven journey. Planned times are what dispatch promised; actual times and odometer
    readings are filled in when the trip starts and ends."""
    __tablename__ = "trips"
    __table_args__ = (Index("ix_trip_org_departure", "organization_id", "planned_departure"),
                      Index("ix_trip_org_vehicle_status", "organization_id", "vehicle_id", "status"))
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vehicles.id"))
    driver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("drivers.id"), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    origin: Mapped[str] = mapped_column(String(160))
    destination: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), default="scheduled")  # scheduled|in_progress|completed|cancelled
    planned_departure: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    planned_arrival: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actual_departure: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    actual_arrival: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    planned_distance_km: Mapped[float | None] = mapped_column(Numeric(9, 1), nullable=True)
    start_odometer_km: Mapped[float | None] = mapped_column(Numeric(10, 1), nullable=True)
    end_odometer_km: Mapped[float | None] = mapped_column(Numeric(10, 1), nullable=True)
    stops: Mapped[int] = mapped_column(Integer, default=0)
    delivered: Mapped[int | None] = mapped_column(Integer, nullable=True)
    failed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)


class Invitation(UUIDPk, Stamped, Base):
    """A single-use link that lets someone join an organization. Only a hash of the token is stored,
    so the link itself can't be read back from the database."""
    __tablename__ = "invitations"
    __table_args__ = (Index("ix_invite_org_email", "organization_id", "email"),)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str] = mapped_column(String(254))
    full_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    role: Mapped[Role] = mapped_column(Enum(Role, name="role"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PlatformInvitation(UUIDPk, Stamped, Base):
    """A single-use link that makes someone an Intrafleet admin. Only a hash of the token is stored."""
    __tablename__ = "platform_invitations"
    email: Mapped[str] = mapped_column(String(254), index=True)
    full_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
