"""Outbound SMTP. Without SMTP settings nothing is sent, and callers are told so."""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr

from ..core.config import get_settings
from ..core.errors import NotConfigured, ProviderError

log = logging.getLogger(__name__)
# Development and tests only: messages that would have been sent.
dev_outbox: list[EmailMessage] = []


def _clean(header: str) -> str:
    return " ".join(header.replace("\r", " ").replace("\n", " ").split())


def build(to: str, subject: str, body: str, *, reply_to: str | None = None, from_name: str | None = None) -> EmailMessage:
    s = get_settings()
    msg = EmailMessage()
    _, address = parseaddr(s.email_from)
    msg["From"] = f'"{_clean(from_name).replace(chr(34), "")}" <{address}>' if from_name else s.email_from
    msg["To"] = _clean(to)
    msg["Subject"] = _clean(subject)[:300]
    if reply_to:
        msg["Reply-To"] = reply_to
    msg["Message-ID"] = make_msgid(domain=address.rsplit("@", 1)[-1] or "localhost")
    msg.set_content(body)
    return msg


def send(msg: EmailMessage) -> str:
    s = get_settings()
    if not s.smtp_host:
        raise NotConfigured("Email is not configured, so this message was not sent")
    try:
        ctx = ssl.create_default_context()
        client = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=20, context=ctx) if s.smtp_ssl else smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20)
        with client:
            if s.smtp_starttls and not s.smtp_ssl:
                client.starttls(context=ctx)
            if s.smtp_username and s.smtp_password:
                client.login(s.smtp_username, s.smtp_password.get_secret_value())
            client.send_message(msg)
    except (OSError, smtplib.SMTPException) as exc:
        raise ProviderError(f"The mail server did not accept the message ({type(exc).__name__})") from exc
    return str(msg["Message-ID"])


def send_account_email(to: str, subject: str, body: str) -> bool:
    """Verification and reset mail. In development without SMTP it goes to the log so you can follow the link."""
    msg = build(to, subject, body)
    s = get_settings()
    if s.email_configured:
        send(msg)
        return True
    if s.is_production:
        raise NotConfigured("Email is not configured")
    dev_outbox.append(msg)
    print(f"[development email, not sent] {subject}\n{body}")  # Bypasses log redaction on purpose; never runs in production.
    return False
