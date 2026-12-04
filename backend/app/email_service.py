"""SMTP email delivery for owner verification and password recovery."""

import smtplib
import ssl
from email.message import EmailMessage

from app.config import get_settings


class EmailConfigurationError(RuntimeError):
    """Raised when authentication email delivery has not been configured."""


def send_auth_email(recipient: str, subject: str, body: str) -> None:
    settings = get_settings()
    if not settings.smtp_host or not settings.smtp_from_email:
        raise EmailConfigurationError("Owner authentication email delivery is not configured.")

    smtp_password = settings.smtp_password
    if settings.smtp_host.lower() == "smtp.gmail.com":
        smtp_password = "".join(smtp_password.split())

    message = EmailMessage()
    message["From"] = settings.smtp_from_email
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(
            settings.smtp_host,
            settings.smtp_port,
            timeout=10,
            context=ssl.create_default_context(),
        ) as server:
            _authenticate(server, settings.smtp_username, smtp_password)
            server.send_message(message)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
        server.ehlo()
        if settings.smtp_use_tls:
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
        _authenticate(server, settings.smtp_username, smtp_password)
        server.send_message(message)


def _authenticate(server, username: str, password: str) -> None:
    if username:
        server.login(username, password)
