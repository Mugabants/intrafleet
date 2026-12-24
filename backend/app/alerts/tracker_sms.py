"""Text alerts sent by the tracker itself, from its own SIM. The app turns a vehicle's speed limit, first zone and
text number into Teltonika `setparam` commands (FMB/FMC920 manual, section 7) and sends them through Traccar.

Used parameters: 6000 = predefined number 1; overspeeding 11100 priority (0 off, 2 high), 11104 max km/h,
7032 SMS to number slot (0 off), 8032 SMS text; geozone 1: 20100 priority, 20101 event (1 = on exit),
20102 eventual records, 20103 frame border (m), 20104 shape (0 = circle), 20105 radius (m), 20106 X = longitude,
20107 Y = latitude, 7025 SMS to slot, 8025 SMS text. The tracker texts one number per event."""
from __future__ import annotations

import re
from dataclasses import dataclass

SLOT = 1  # the vehicle's text number goes in predefined number 1 (ID 6000)
MAX_COMMAND = 160


@dataclass(frozen=True)
class TrackerZone:
    name: str
    center_lat: float
    center_lon: float
    radius_km: float


def normalise_phone(raw: str) -> str:
    """Zimbabwe numbers may be typed locally (07…); the tracker needs the international form (+263…)."""
    digits = re.sub(r"[\s\-()]", "", raw or "")
    if re.fullmatch(r"0\d{9}", digits):
        digits = "+263" + digits[1:]
    elif re.fullmatch(r"263\d{9}", digits):
        digits = "+" + digits
    if not re.fullmatch(r"\+\d{8,15}", digits):
        raise ValueError("Enter a phone number such as 0770 000 000 or +263 770 000 000")
    return digits


def _text(s: str) -> str:
    """SMS text the tracker sends; ; and : would end the setparam value early."""
    return re.sub(r"[;:]", " ", s).strip()[:100]


def tracker_commands(registration: str, limit_kmh: float | None, zone: TrackerZone | None,
                     number: str | None) -> list[str]:
    """The setparam commands that make the tracker text `number` about speeding and leaving `zone`."""
    sms_to = str(SLOT) if number else "0"
    speed = {11100: "2" if limit_kmh else "0", 7032: sms_to if limit_kmh else "0"}
    if limit_kmh:
        speed[11104] = str(round(limit_kmh))
        speed[8032] = _text(f"{registration} over {round(limit_kmh)} km/h limit")
    geo = {20100: "2" if zone else "0", 7025: sms_to if zone else "0"}
    if zone:
        geo.update({20101: "1", 20102: "0", 20103: "0", 20104: "0", 20105: str(round(zone.radius_km * 1000)),
                    20106: f"{zone.center_lon:.6f}", 20107: f"{zone.center_lat:.6f}",
                    8025: _text(f"{registration} left {zone.name}")})
    cmds = []
    if number:
        cmds.append(f"setparam {6000 + SLOT - 1}:{number}")
    for group in (speed, geo):
        cmd = "setparam "
        for pair in (f"{k}:{v}" for k, v in group.items()):
            if len(cmd) + 1 + len(pair) > MAX_COMMAND:  # a long name doesn't fit: carry on in another command
                cmds.append(cmd.rstrip(";"))
                cmd = "setparam "
            cmd += pair + ";"
        cmds.append(cmd.rstrip(";"))
    return cmds
