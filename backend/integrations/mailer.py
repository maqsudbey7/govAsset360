"""Notification delivery adapter. SMTP when configured.

Without SMTP nothing is sent: in `development` the message is written to the server log so the
flow can be exercised locally; elsewhere only a warning is logged (never the secret link).
"""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from config import get_settings

log = logging.getLogger("govasset.mail")


def send_email(to: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not settings.smtp_host:
        if settings.environment == "development":
            log.warning("SMTP not configured; development-only output\nTo: %s\n%s", to, body)
        else:
            log.warning("SMTP not configured; message '%s' was NOT sent", subject)
        return
    message = EmailMessage()
    message["From"] = settings.smtp_from or settings.smtp_user
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_starttls:
                # The default smtplib context does not verify certificates.
                smtp.starttls(context=ssl.create_default_context(cafile=settings.smtp_ca_file))
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password or "")
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException):
        log.exception("Email delivery failed")
