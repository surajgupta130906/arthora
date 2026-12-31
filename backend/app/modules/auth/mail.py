"""Private development mailbox and authenticated SMTP submission."""

import hashlib
import hmac
import logging
import os
import secrets
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage

from cryptography.fernet import Fernet
from fastapi import HTTPException

from app.core.config import BASE_DIR, settings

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
    return hmac.new(key(), f"arthora-mail:{user_id}:{purpose}:{code}".encode(), hashlib.sha256).hexdigest()


def mailbox(email, purpose):
    return LOCAL / (token_digest(email) + "-" + purpose + ".txt")


def deliver(email, purpose, code):
    try:
        if settings.AUTH_MAIL_MODE == "local" and settings.APP_ENV in ("development", "test"):
            LOCAL.mkdir(mode=0o700, exist_ok=True)
            with os.fdopen(
                os.open(mailbox(email, purpose), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w"
            ) as f:
                f.write(code)
            return
        msg = EmailMessage()
        action = "verify your email" if purpose == "verify" else "reset your password"
        msg["From"], msg["To"] = settings.SMTP_FROM, email
        msg["Subject"] = "Arthora · Code to " + action
        msg.set_content(
            f"Use {code} to {action} in Arthora within 10 minutes. "
            "Do not share this code. If you did not request it, ignore this email."
        )
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=12) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if settings.SMTP_USERNAME:
                smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD.get_secret_value())
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException, ValueError):
        logging.getLogger(__name__).error("Account email delivery failed. Check mail configuration.")


def send(db, tasks, user, purpose):
    now = utc_now()
    row = db.get(MailCode, (user.id, purpose), with_for_update=True)
    if row and row.expires_at > now + LIFETIME - timedelta(minutes=1):
        return
    if not row:
        row = MailCode(user_id=user.id, purpose=purpose)
        db.add(row)
    code = f"{secrets.randbelow(100_000_000):08}"
    row.digest, row.expires_at, row.attempts = signature(user.id, purpose, code), now + LIFETIME, 0
    tasks.add_task(deliver, user.email, purpose, code)


def consume(db, user, purpose, code):
    row = db.get(MailCode, (user.id, purpose), with_for_update=True) if user else None
    if row and row.expires_at > utc_now() and row.attempts < 5:
        if hmac.compare_digest(row.digest, signature(user.id, purpose, code)):
            db.delete(row)
            return
        row.attempts += 1
        db.commit()
    raise HTTPException(400, "Invalid or expired code. Request a new one if needed.")
