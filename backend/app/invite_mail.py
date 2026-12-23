"""The email that carries an invitation link. The admin also sees the link, so a failed email never blocks anyone."""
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
