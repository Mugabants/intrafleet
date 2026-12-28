"""The emails that carry a one-time link or code: invitations, password resets and sign-in codes."""
from __future__ import annotations

from datetime import datetime

from app.alerts.mailer import send_email
from app.core.config import get_settings


def send_invite(*, email: str, name: str | None, organization: str, token: str, expires_at: datetime) -> str:
    """Returns the mailer's status: "sent", "not_configured" or "failed"."""
    organization, name = " ".join(organization.split()), " ".join((name or "").split())  # no line breaks in headers
    body = (f"Hello{' ' + name if name else ''},\n\n"
            f"You've been invited to join {organization}. Open this link to accept and sign in to Intrafleet:\n\n"
            f"{get_settings().app_url.rstrip('/')}/invite/{token}\n\n"
            f"The link works once and expires on {expires_at.day} {expires_at:%B %Y}. "
            "It's only for you, so please don't forward it.\n\n"
            "If you weren't expecting this, you can ignore this email.\n")
    return send_email([email], f"Invitation to join {organization}", body, sender="Intrafleet")


def send_reset(*, email: str, name: str | None, token: str, hours: int) -> str:
    """Returns the mailer's status, like send_invite."""
    name = " ".join((name or "").split())
    body = (f"Hello{' ' + name if name else ''},\n\n"
            "Open this link to choose a new password for Intrafleet:\n\n"
            f"{get_settings().app_url.rstrip('/')}/reset-password/{token}\n\n"
            f"The link works once and expires in {hours} {'hour' if hours == 1 else 'hours'}. "
            "Don't forward it: anyone who has it can use your account.\n\n"
            "If you didn't expect this, you can ignore this email. Your password stays the same.\n")
    return send_email([email], "Choose a new Intrafleet password", body, sender="Intrafleet")


def send_code(*, email: str, name: str | None, code: str, minutes: int) -> str:
    """Returns the mailer's status, like send_invite."""
    name = " ".join((name or "").split())
    body = (f"Hello{' ' + name if name else ''},\n\n"
            f"Your Intrafleet sign-in code is {code}\n\n"
            f"It works once, for {minutes} minutes. Never give it to anyone, whoever they say they are.\n\n"
            "If you aren't signing in right now, someone knows your password. Change it straight away.\n")
    return send_email([email], "Your Intrafleet sign-in code", body, sender="Intrafleet")
