"""Shared account limits, device labels and authenticator checks."""

import secrets
import time
from datetime import timedelta

import pyotp
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from . import mail, registration
from .models import AuthLimit, AuthSession, Factor, MailCode, SecurityEvent
from .security import token_digest, utc_now


def device(request):
    agent = request.headers.get("user-agent", "")[:512].lower()
    browser = next(
        (
            v
            for k, v in [("edg/", "Edge"), ("firefox", "Firefox"), ("chrome", "Chrome"), ("safari", "Safari")]
            if k in agent
        ),
        "Other browser",
    )
    system = next(
        (
            v
            for k, v in [
                ("android", "Android"),
                ("iphone", "iOS"),
                ("ipad", "iPadOS"),
                ("windows", "Windows"),
                ("macintosh", "macOS"),
                ("linux", "Linux"),
            ]
            if k in agent
        ),
        "unknown OS",
    )
    return f"{browser} · {system}"


def record(db, user, request, action):
    db.add(SecurityEvent(user_id=user.id, created_at=utc_now(), action=action, device=device(request)))


def limit(db, request, name, identity, maximum=10):
    # Atomic fixed-window counters shared by workers. Ignore browser-supplied forwarding headers.
    now = utc_now()
    until = now.replace(minute=(now.minute // 10) * 10, second=0, microsecond=0) + timedelta(minutes=10)
    peer = request.client.host if request.client else "unknown"
    for group, value, cap in (("source", peer, 60), ("account", identity, maximum)):
        bucket = token_digest(f"{until}:{name}:{group}:{value}")
        values = dict(bucket=bucket, expires_at=until, hits=1)
        if db.get_bind().dialect.name == "sqlite":
            stmt = (
                sqlite_insert(AuthLimit)
                .values(**values)
                .on_conflict_do_update(index_elements=["bucket"], set_={"hits": AuthLimit.hits + 1})
            )
        else:
            stmt = mysql_insert(AuthLimit).values(**values).on_duplicate_key_update(hits=AuthLimit.hits + 1)
        db.execute(stmt)
        if db.scalar(select(AuthLimit.hits).where(AuthLimit.bucket == bucket)) > cap:
            db.commit()
            raise HTTPException(
                429,
                "Too many attempts. Please try again later.",
                headers={"Retry-After": str(1 + int((until - now).total_seconds()))},
            )
    db.commit()


def check_factor(factor, code):
    # The caller locks the user and factor until the action is committed.
    if not factor or factor.setup_expires is not None:
        return False
    hashed = token_digest(code.strip().upper())
    if hashed in factor.recoveries:
        factor.recoveries = [key for key in factor.recoveries if key != hashed]
        return True
    try:
        secret = Fernet(mail.key()).decrypt(factor.encrypted_secret.encode()).decode()
    except InvalidToken:
        raise HTTPException(503, "Authenticator unavailable. Check the server key.") from None
    totp = pyotp.TOTP(secret)
    step = int(time.time()) // totp.interval
    for candidate in (step, step - 1, step + 1):
        if candidate > (factor.last_step or 0) and secrets.compare_digest(
            totp.at(candidate * totp.interval).encode(), code.encode()
        ):
            factor.last_step = candidate
            return True
    return False


def cleanup(db):
    registration.purge_pending(db)
    now = utc_now()
    for model, condition in (
        (AuthLimit, AuthLimit.expires_at <= now),
        (MailCode, MailCode.expires_at <= now),
        (Factor, Factor.setup_expires <= now),
        (AuthSession, AuthSession.expires_at <= now),
        (SecurityEvent, SecurityEvent.created_at < now - timedelta(days=90)),
    ):
        db.execute(delete(model).where(condition))
    db.commit()
