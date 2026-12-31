"""Private development mailbox and authenticated SMTP submission."""

import hashlib
import hmac
import json
import logging
import os
import secrets
import smtplib
import ssl
import time
from datetime import timedelta
from email.message import EmailMessage

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException

from app.core.config import BASE_DIR, settings

from . import local_inbox
from .messages import render
from .models import MailCode
from .security import token_digest, utc_now

LOCAL = BASE_DIR / ".auth-local"
LIFETIME = timedelta(minutes=10)


def key():
    if settings.AUTH_SECRET_KEY:
        return settings.AUTH_SECRET_KEY.get_secret_value().encode()
    if settings.APP_ENV not in ("development", "test"):
        raise RuntimeError("Missing private authentication key")
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    path = LOCAL / "key"
    if not path.exists():
        try:
            with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as f:
                f.write(Fernet.generate_key())
        except FileExistsError:
            pass
    return path.read_bytes()


def signature(user_id, purpose, code):
    return hmac.new(
        key(), f"arthora-mail:{settings.AUTH_MAIL_MODE}:{user_id}:{purpose}:{code}".encode(), hashlib.sha256
    ).hexdigest()


def mailbox(email, purpose):
    return LOCAL / (token_digest(email) + "-" + purpose + ".txt")


def seal(*fields):
    return Fernet(key()).encrypt(json.dumps([settings.AUTH_MAIL_MODE, *fields]).encode()).decode()


def unseal(value, ttl):
    try:
        fields = json.loads(Fernet(key()).decrypt(value.encode(), ttl=ttl))
        if not isinstance(fields, list) or fields[:1] != [settings.AUTH_MAIL_MODE]:
            return []
        return fields[1:]
    except (InvalidToken, ValueError):
        return []


def read_link(token, purpose):
    fields = unseal(token, 600)
    if not isinstance(fields, list) or len(fields) != 5 or fields[:2] != ["mail-link", purpose]:
        raise HTTPException(400, "This link is invalid or expired. Request a new email.")
    return fields[2:]


def cookie(response, name, value, age):
    response.set_cookie(
        name,
        value,
        max_age=age,
        httponly=True,
        secure=settings.AUTH_APP_URL.lower().startswith("https://"),
        samesite="lax",
        path="/api/v1/auth",
    )


def mark_browser(response, email, user_id):
    # Same cookie shape on duplicate registration. Only the correct password can
    # obtain a marker tied to an existing user. A link alone cannot activate them.
    cookie(response, "arthora-check-" + token_digest(email)[:16], seal("check", user_id), 600)


def check_browser(request, email, user_id):
    value = request.cookies.get("arthora-check-" + token_digest(email)[:16], "")
    if unseal(value, 600) != ["check", user_id]:
        raise HTTPException(
            400, "Open the link in the browser where you started, or enter the email code there."
        )


def recognize(request, response, tasks, user, label):
    # Recognition only suppresses duplicate alerts. It never authorizes a request.
    name = "arthora-device-" + token_digest(user.email)[:16]
    age = 90 * 86400
    expected = ["browser", user.id, label]
    if unseal(request.cookies.get(name, ""), age) != expected:
        tasks.add_task(deliver, user.email, "device", label)
    cookie(response, name, seal(*expected), age)


def trace(message, *args):
    # Development diagnostics only. Never include recipients, provider replies or codes.
    if settings.APP_ENV in ("development", "test"):
        logging.getLogger("uvicorn.error").info("Arthora mail: " + message, *args)


def deliver(email, purpose, value, user_id=None):
    trace("Starting %s via %s.", purpose, settings.AUTH_MAIL_MODE)
    url = None
    if purpose in ("verify", "reset"):
        token = seal("mail-link", purpose, user_id, email, value)
        url = f"{settings.AUTH_APP_URL.rstrip('/')}/#arthora-{purpose}={token}"
    subject, plain, html = render(purpose, value, url)
    if settings.AUTH_MAIL_MODE == "local":
        if settings.APP_ENV in ("development", "test"):
            try:
                local_inbox.store(LOCAL, email, purpose, value if url else None, html)
            except OSError:
                logging.getLogger(__name__).error("Local inbox unavailable. Check folder permissions.")
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.SMTP_FROM, email, subject
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    # Retries run after the HTTP response. Never log the server reply or message.
    accepted = False
    for attempt, delay in enumerate((0, 2, 8), 1):
        if delay:
            time.sleep(delay)
        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=12) as smtp:
                smtp.starttls(context=ssl.create_default_context())
                if settings.SMTP_USERNAME:
                    smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD.get_secret_value())
                smtp.send_message(msg)
                accepted = True
                trace("SMTP accepted %s. Check the recipient inbox and spam folder.", purpose)
            return
        except (OSError, smtplib.SMTPException, ValueError) as exc:
            if accepted:
                # Failure during QUIT must not repeat an already accepted message.
                return
            status = getattr(exc, "smtp_code", None)
            if isinstance(exc, smtplib.SMTPRecipientsRefused):
                status = next((code for code, _ in exc.recipients.values()), None)
            trace(
                "SMTP attempt %d failed (%s, status %s).",
                attempt,
                type(exc).__name__,
                status or "unavailable",
            )
            permanent = isinstance(
                exc, (ValueError, ssl.SSLCertVerificationError, smtplib.SMTPNotSupportedError)
            )
            if isinstance(exc, smtplib.SMTPResponseException):
                permanent = exc.smtp_code >= 500
            if isinstance(exc, smtplib.SMTPRecipientsRefused):
                permanent = all(status >= 500 for status, _ in exc.recipients.values())
            if permanent or attempt == 3:
                logging.getLogger(__name__).error(
                    "Account email delivery failed after %d attempt(s). Check SMTP settings.", attempt
                )
                return
            logging.getLogger(__name__).warning("Temporary SMTP failure. Retrying account email.")


def clear_local(email, purpose, code):
    if settings.AUTH_MAIL_MODE == "local" and settings.APP_ENV in ("development", "test"):
        try:
            local_inbox.discard(LOCAL, email, purpose, code)
        except OSError:
            logging.getLogger(__name__).warning("Could not remove a used local message.")


def send(db, tasks, user, purpose):
    now = utc_now()
    row = db.get(MailCode, (user.id, purpose), with_for_update=True)
    if (
        row
        and row.delivery_channel == settings.AUTH_MAIL_MODE
        and row.expires_at > now + LIFETIME - timedelta(minutes=1)
    ):
        trace("Skipped %s during the 60-second cooldown. Use the latest message.", purpose)
        return
    if not row:
        row = MailCode(user_id=user.id, purpose=purpose)
        db.add(row)
    code = f"{secrets.randbelow(100_000_000):08}"
    # Do not reissue the previous code, even on a random collision.
    while row.digest and hmac.compare_digest(row.digest, signature(user.id, purpose, code)):
        code = f"{secrets.randbelow(100_000_000):08}"
    row.delivery_channel = settings.AUTH_MAIL_MODE
    row.digest, row.expires_at, row.attempts = signature(user.id, purpose, code), now + LIFETIME, 0
    tasks.add_task(deliver, user.email, purpose, code, user.id)


def consume(db, user, purpose, code, *, from_link=False):
    row = db.get(MailCode, (user.id, purpose), with_for_update=True) if user else None
    if (
        row
        and row.delivery_channel == settings.AUTH_MAIL_MODE
        and row.expires_at > utc_now()
        and row.attempts < 5
    ):
        if hmac.compare_digest(row.digest, signature(user.id, purpose, code)):
            db.delete(row)
            return
        if not from_link:
            row.attempts += 1
            db.commit()
    raise HTTPException(400, "Invalid or expired code. Request a new one if needed.")
