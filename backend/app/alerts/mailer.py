"""Send emails (alerts and invitations) through Gmail (or any STARTTLS SMTP server). The password never appears in logs.

Try it from the backend folder:  python -m app.alerts.mailer you@example.com
"""
from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formataddr

from app.core.config import get_settings

log = logging.getLogger("intrafleet.mail")


def send_email(to: list[str], subject: str, body: str, smtp_factory=smtplib.SMTP, sender: str = "Intrafleet alerts") -> str:
    """Returns "sent", "not_configured", "no_recipients" or "failed"."""
    s = get_settings()
    if not to:
        return "no_recipients"
    if not (s.smtp_user and s.smtp_password):
        return "not_configured"
    msg = EmailMessage()
    msg["From"] = formataddr((sender, s.smtp_from or s.smtp_user))
    msg["To"] = ", ".join(to)
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtp_factory(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:
        log.warning("Email failed: %s", type(e).__name__)  # the exception text can echo credentials
        return "failed"
    return "sent"


async def send_email_async(to: list[str], subject: str, body: str) -> str:
    """send_email in a worker thread, so the server keeps answering while the email goes out."""
    return await asyncio.to_thread(send_email, to, subject, body)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python -m app.alerts.mailer you@example.com")
        raise SystemExit(2)
    status = send_email([sys.argv[1]], "Intrafleet test email", "If you can read this, alert emails work.")
    print(status)
    raise SystemExit(0 if status == "sent" else 1)
