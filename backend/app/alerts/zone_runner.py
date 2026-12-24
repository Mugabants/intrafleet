"""The background zone check, run in the same pass as the speed check. For each vehicle with zones it reads new
positions from Traccar once, runs them through the zone rule for each zone, and records leave/return alerts and
sends emails. While it is outside its zones, each town it enters is an alert too. Where it got to is kept in
zone_watch and town_watch, so a restart never repeats an alert or an email."""
from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.alerts.geofence import ZoneState, distance_km, evaluate_zone
from app.alerts.towns import HOME, NOWHERE, TownState, evaluate_towns
from app.core.config import get_settings
from app.models import Alert, Organization, TownWatch, Vehicle, VehicleZone, Zone, ZoneWatch
from app.places.lookup import load_places
from app.roads.lookup import load_roads
from app.traccar.client import TraccarClient, TraccarError
from app.traccar.normalise import NormPosition, normalise_position

log = logging.getLogger("intrafleet.alerts")

WORDING = {"exit": ("zone_exit", "warning", "left"), "outside_at_start": ("zone_exit", "warning", "is outside"),
           "enter": ("zone_enter", "info", "is back in")}


def _place(p: NormPosition, leaving: set[str]) -> str | None:
    text = load_places().text(p.lat, p.lon, leaving)
    return f"{text} (outside the zone)" if text in leaving else text  # a zone smaller than its town


def _where(p: NormPosition, place: str | None) -> str:
    road = load_roads().match(p.lat, p.lon, p.course)
    on = f", on {road.name}" if road and road.name and road.along else ""
    return (f"in {place}" if place else f"near {p.address or f'{p.lat:.5f}, {p.lon:.5f}'}") + on


def _describe(v: Vehicle, org: Organization, what: str, at: datetime, where: str) -> str:
    local = at.astimezone(ZoneInfo(org.timezone or "UTC")).strftime("%H:%M on %d %b %Y")
    who = f"{v.registration} ({v.name})" if v.name else v.registration
    return f"{who} {what} at {local}{where}."


async def check_vehicle_zones(db: Session, client: TraccarClient, v: Vehicle, now: datetime, send, *,
                              first_look_back, max_look_back, utc) -> int:
    """Check one vehicle against each of its zones; returns how many alerts it raised."""
    pairs = db.execute(select(Zone, ZoneWatch).join(VehicleZone, VehicleZone.zone_id == Zone.id)
                       .outerjoin(ZoneWatch, (ZoneWatch.zone_id == Zone.id) & (ZoneWatch.vehicle_id == v.id))
                       .where(VehicleZone.vehicle_id == v.id, Zone.deleted_at.is_(None))).all()
    if not pairs:
        return 0
    starts = {}
    for zone, watch in pairs:
        checked = utc(watch.checked_until) if watch else None
        start = max(checked or now - first_look_back, now - max_look_back)
        if v.tracker_assigned_at is not None:
            start = max(start, utc(v.tracker_assigned_at))
        starts[zone.id] = (start, checked)
    town_watch = db.get(TownWatch, v.id) or TownWatch(vehicle_id=v.id, streak=0, seen={})
    town_checked = utc(town_watch.checked_until)
    town_start = max(town_checked or now - first_look_back, now - max_look_back)
    if v.tracker_assigned_at is not None:
        town_start = max(town_start, utc(v.tracker_assigned_at))
    try:
        rows = await client.route([v.traccar_device_id], min(town_start, *(s for s, _ in starts.values())), now)
    except TraccarError as e:
        log.warning("Zone check skipped for %s: %s", v.registration, e)
        return 0
    all_positions = [p for p in map(normalise_position, rows)
                     if p and p.device_id == v.traccar_device_id and p.fix_time is not None]
    org = db.get(Organization, v.organization_id)
    names = {zone.name for zone, _ in pairs}
    to_email: list[tuple[Alert, str, str]] = []

    def raise_alert(kind: str, severity: str, key: str, p: NormPosition, what: str, place: str | None, where: str,
                    zone_id=None) -> None:
        alert = Alert(organization_id=v.organization_id, vehicle_id=v.id, zone_id=zone_id, kind=kind, severity=severity,
                      status="open", dedupe_key=f"{kind}:{v.id}:{key}:{p.fix_time.isoformat()}", started_at=p.fix_time,
                      lat=p.lat, lon=p.lon, place=place, description=_describe(v, org, what, p.fix_time, where))
        db.add(alert)
        body = (f"{alert.description}\n\nSee all alerts: {get_settings().app_url.rstrip('/')}/dashboard/alerts\n\n"
                "You get this email because you're on this vehicle's alert list in Intrafleet.")
        to_email.append((alert, f"{v.registration} {what}", body))

    left_at = set()
    for zone, watch in pairs:
        start, checked = starts[zone.id]
        positions = [p for p in all_positions if p.fix_time >= start and (checked is None or p.fix_time > checked)]
        watch = watch or ZoneWatch(vehicle_id=v.id, zone_id=zone.id, streak=0)
        state = ZoneState(inside=watch.inside, streak=watch.streak or 0, pending=watch.pending)
        state, events = evaluate_zone(state, positions, zone.center_lat, zone.center_lon, zone.radius_km)
        for e in events:
            kind, severity, verb = WORDING[e.kind]
            p = e.position
            place = _place(p, names if kind == "zone_exit" else set())
            raise_alert(kind, severity, str(zone.id), p, f"{verb} {zone.name}", place, f", {_where(p, place)}", zone.id)
            if kind == "zone_exit":
                left_at.add(p.fix_time)
        watch.inside, watch.streak, watch.pending = state.inside, state.streak, state.pending
        watch.checked_until = max((p.fix_time for p in positions), default=checked or start)
        db.add(watch)

    def town(p: NormPosition) -> str:
        if any(distance_km(z.center_lat, z.center_lon, p.lat, p.lon) <= z.radius_km for z, _ in pairs):
            return HOME
        name = load_places().town_at(p.lat, p.lon)
        return NOWHERE if name is None or name in names else name  # the edge of Harare is still Harare

    positions = [p for p in all_positions if p.fix_time >= town_start and (town_checked is None or p.fix_time > town_checked)]
    towns, entered = evaluate_towns(TownState(town_watch.current, town_watch.pending, town_watch.streak or 0,
                                              {k: datetime.fromisoformat(t) for k, t in (town_watch.seen or {}).items()}),
                                    positions, town)
    for name, p in entered:
        if p.fix_time not in left_at:  # straight from the zone into a town: the alert for leaving says so
            road = _where(p, name).removeprefix(f"in {name}")
            raise_alert("town_enter", "info", name[:40], p, f"entered {name}", name, road)
    town_watch.current, town_watch.pending, town_watch.streak = towns.current, towns.pending, towns.streak
    town_watch.seen = {k: t.isoformat() for k, t in towns.seen.items()}
    town_watch.checked_until = max((p.fix_time for p in positions), default=town_checked or town_start)
    db.add(town_watch)
    db.commit()  # recorded before emailing: a crash mid-send never repeats the alert
    for alert, subject, body in to_email:
        alert.email_status = await send(list(v.alert_emails or []), subject, body)
        db.commit()
    return len(to_email)
