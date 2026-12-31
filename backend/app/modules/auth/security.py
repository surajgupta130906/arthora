"""Password hashing and opaque, revocable bearer sessions."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.modules.auth.models import AuthSession


def utc_now() -> datetime:
    # MySQL DATETIME stores UTC without an offset.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=32768, r=8, p=3, maxmem=134217728)
    return f"scrypt-v1:{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        version, salt, expected = stored.split(":")
        if version != "scrypt-v1":
            return False
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                                n=32768, r=8, p=3, maxmem=134217728)
        return hmac.compare_digest(digest.hex(), expected)
    except (ValueError, TypeError):
        return False


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_session(db: Session, user_id: int, device: str) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires = utc_now() + timedelta(hours=12)
    db.add(AuthSession(user_id=user_id, token_hash=token_digest(token), expires_at=expires, device=device, created_at=utc_now()))
    return token, expires
