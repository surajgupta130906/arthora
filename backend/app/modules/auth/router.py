import base64
import re
import secrets
from datetime import timedelta
from typing import Annotated

import pyotp
import qrcode
from cryptography.fernet import Fernet
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
)
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator
from qrcode.image.svg import SvgPathImage
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.modules.auth.dependencies import bearer, current_user
from app.modules.auth.security import (
    hash_password,
    issue_session,
    token_digest,
    utc_now,
    verify_password,
)
from app.modules.organizations.models import Membership, Organization

from . import domains, mail, registration
from .controls import check_factor, device, limit, record
from .models import AuthSession, Factor, MailCode, SecurityEvent, User

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


Password = Annotated[str, Field(min_length=12, max_length=128)]
Code = Annotated[str, Field(max_length=32)]


class Address(BaseModel):
    email: Annotated[str, Field(min_length=3, max_length=255)]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9._%+'-]+@[a-z0-9.-]+", value):
            raise ValueError("Invalid email")
        local, domain = value.split("@")
        if not local or "." not in domain or domain.startswith(".") or domain.endswith("."):
            raise ValueError("Invalid email")
        return value


class Credentials(Address):
    password: Password


class Login(Credentials):
    email_code: Code = ""
    factor_code: Code = ""


class Registration(Credentials):
    full_name: Annotated[str, Field(min_length=1, max_length=100)]
    organization_name: Annotated[str, Field(min_length=1, max_length=150)]

    @field_validator("full_name", "organization_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Name must not be blank")
        return value.strip()


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    memberships = db.execute(
        select(Membership, Organization)
        .join(Organization, Organization.id == Membership.organization_id)
        .where(Membership.user_id == user.id, Organization.is_active.is_(True))
    ).all()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "workspaces": [
            {"id": org.id, "name": org.name, "role": member.role.value} for member, org in memberships
        ],
    }


class Challenge(BaseModel):
    password: Password
    factor_code: Code = ""


class PasswordChange(Challenge):
    new_password: Password


class Reset(Address):
    email_code: Code
    new_password: Password
    factor_code: Code = ""


def session_hash(credentials):
    return token_digest(credentials.credentials)


def revoke(db, user, keep=None):
    stmt = delete(AuthSession).where(AuthSession.user_id == user.id)
    if keep:
        stmt = stmt.where(AuthSession.token_hash != keep)
    db.execute(stmt)


def authorize(db, user, credentials, request, password):
    limit(db, request, "settings", user.id)
    locked = db.get(User, user.id, with_for_update=True, populate_existing=True)
    session = db.scalar(
        select(AuthSession.id)
        .where(
            AuthSession.user_id == user.id,
            AuthSession.token_hash == session_hash(credentials),
            AuthSession.expires_at > utc_now(),
        )
        .with_for_update()
    )
    if not session or not locked.is_active:
        raise HTTPException(401, "Sign in again.")
    if not verify_password(password, locked.password_hash):
        record(db, locked, request, "Account change rejected")
        db.commit()
        raise HTTPException(400, "Check your current password.")


@router.post("/register", status_code=201)
def register(
    data: Registration,
    request: Request,
    response: Response,
    tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    limit(db, request, "register", data.email, 4)
    domains.check_registration(data.email)
    registration.purge_pending(db)
    existing = select(User).where(User.email == data.email).with_for_update()
    user = db.scalar(existing)
    created = False
    if user is None:
        user = User(
            email=data.email,
            full_name=data.full_name,
            password_hash=hash_password(data.password),
            is_active=True,
            email_channel=settings.AUTH_MAIL_MODE,
            pending_workspace=data.organization_name,
            pending_until=utc_now() + registration.PENDING_LIFETIME,
        )
        db.add(user)
        try:
            db.flush()
            created = True
        except IntegrityError:
            db.rollback()
            # A concurrent signup may have inserted the same email.
            user = db.scalar(existing)
            if user is None:
                raise
    if not created:
        # Repeat signup may resume verification, never replace the stored details.
        matches = verify_password(data.password, user.password_hash)
        if not matches or not registration.available(user) or registration.verified(user):
            mail.mark_browser(response, data.email, 0)
            mail.trace("Signup skipped. No code sent. Use Sign in with the original password.")
            return {"step": "verify"}
    mail.send(db, tasks, user, "verify")
    mail.mark_browser(response, user.email, user.id)
    record(db, user, request, "Account registered" if created else "Verification requested again")
    db.commit()
    return {"step": "verify"}


@router.post("/login")
def login(
    data: Login, request: Request, response: Response, tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    limit(db, request, "login", data.email)
    user = db.scalar(select(User).where(User.email == data.email).with_for_update())
    valid = verify_password(
        data.password, user.password_hash if user else "scrypt-v1:" + "00" * 16 + ":" + "00" * 64
    )
    if valid and user and user.email_channel == "smtp" and settings.AUTH_MAIL_MODE == "local":
        raise HTTPException(403, "This account requires email delivery. Start Arthora in SMTP mode.")
    if not registration.available(user) or not valid:
        if user:
            record(db, user, request, "Failed sign-in")
            db.commit()
        raise HTTPException(401, "Invalid email or password")
    if not registration.verified(user):
        if not data.email_code:
            if settings.AUTH_MAIL_MODE == "smtp" and user.email_channel != "smtp":
                domains.check_registration(user.email)
            mail.mark_browser(response, user.email, user.id)
            mail.send(db, tasks, user, "verify")
            db.commit()
            return {"step": "verify"}
        mail.consume(db, user, "verify", data.email_code)
        tasks.add_task(mail.clear_local, user.email, "verify", data.email_code)
        registration.activate(db, user)
        revoke(db, user)
        record(db, user, request, "Email verified")
    factor = db.get(Factor, user.id, with_for_update=True)
    if factor and factor.setup_expires is None:
        if not data.factor_code:
            db.commit()
            return {"step": "factor"}
        count = len(factor.recoveries)
        if not check_factor(factor, data.factor_code):
            record(db, user, request, "Failed two-factor sign-in")
            db.commit()
            raise HTTPException(400, "Invalid or already used code. Try the next code or a recovery code.")
        if count != len(factor.recoveries):
            record(db, user, request, "Recovery code used")
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at <= utc_now()))
    token, expires = issue_session(db, user.id, device(request))
    mail.recognize(request, response, tasks, user, device(request))
    record(db, user, request, "Signed in")
    db.commit()
    return {"access_token": token, "token_type": "bearer", "expires_at": expires.isoformat() + "Z"}


@router.post("/forgot-password", status_code=202)
def forgot(data: Address, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    limit(db, request, "forgot", data.email, 4)
    user = db.scalar(select(User).where(User.email == data.email, User.is_active.is_(True)).with_for_update())
    if registration.recoverable(user):
        mail.send(db, tasks, user, "reset")
        record(db, user, request, "Password recovery requested")
    db.commit()
    return {"message": "If the account exists, a reset code will be sent."}


def replace_password(db, user, password, request, action):
    if verify_password(password, user.password_hash):
        raise HTTPException(400, "Choose a different password.")
    user.password_hash = hash_password(password)
    revoke(db, user)
    db.execute(delete(MailCode).where(MailCode.user_id == user.id))
    db.execute(delete(Factor).where(Factor.user_id == user.id, Factor.setup_expires.is_not(None)))
    record(db, user, request, action)
    db.commit()


class MailLink(BaseModel):
    token: Annotated[str, Field(min_length=1, max_length=1500)]


class LinkReset(MailLink):
    new_password: Password
    factor_code: Code = ""


def link_owner(data, purpose, request, db):
    user_id, email, code = mail.read_link(data.token, purpose)
    if purpose == "verify":
        mail.check_browser(request, email, user_id)
    limit(db, request, purpose, email)
    user = db.scalar(
        select(User)
        .where(User.id == user_id, User.email == email, User.is_active.is_(True))
        .with_for_update()
    )
    if not registration.available(user) or (purpose == "reset" and not registration.recoverable(user)):
        raise HTTPException(400, "Invalid or expired link. Request a new email.")
    mail.consume(db, user, purpose, code, from_link=True)
    return user, code


@router.post("/verify-link", status_code=204)
def verify_link(data: MailLink, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    user, code = link_owner(data, "verify", request, db)
    if registration.verified(user):
        raise HTTPException(400, "This email is already verified. Sign in again.")
    registration.activate(db, user)
    revoke(db, user)
    record(db, user, request, "Email verified by link")
    db.commit()
    tasks.add_task(mail.clear_local, user.email, "verify", code)


@router.post("/reset-link", status_code=204)
def reset_link(data: LinkReset, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    user, code = link_owner(data, "reset", request, db)
    finish_reset(db, user, data, request, tasks, code)


@router.post("/reset-password", status_code=204)
def reset_password(data: Reset, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    limit(db, request, "reset", data.email)
    user = db.scalar(select(User).where(User.email == data.email, User.is_active.is_(True)).with_for_update())
    mail.consume(db, user if registration.recoverable(user) else None, "reset", data.email_code)
    finish_reset(db, user, data, request, tasks, data.email_code)


def finish_reset(db, user, data, request, tasks, code):
    factor = db.get(Factor, user.id, with_for_update=True)
    if factor and factor.setup_expires is None and not check_factor(factor, data.factor_code):
        raise HTTPException(400, "Enter a fresh authenticator or recovery code.")
    db.flush()
    registration.activate(db, user)
    replace_password(db, user, data.new_password, request, "Password reset · all sessions revoked")
    tasks.add_task(mail.clear_local, user.email, "reset", code)
    tasks.add_task(mail.deliver, user.email, "password", device(request))


@router.post("/change-password", status_code=204)
def change_password(
    data: PasswordChange,
    tasks: BackgroundTasks,
    request: Request,
    user: User = Depends(current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
):
    authorize(db, user, credentials, request, data.password)
    factor = db.get(Factor, user.id, with_for_update=True)
    if factor and factor.setup_expires is None and not check_factor(factor, data.factor_code):
        raise HTTPException(400, "Enter a fresh authenticator or recovery code.")
    replace_password(db, user, data.new_password, request, "Password changed · all sessions revoked")
    tasks.add_task(mail.deliver, user.email, "password", device(request))


@router.post("/logout", status_code=204)
def logout(
    request: Request,
    user: User = Depends(current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
):
    db.execute(
        delete(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.token_hash == session_hash(credentials)
        )
    )
    record(db, user, request, "Signed out")
    db.commit()


def stamp(value):
    return value.isoformat(timespec="seconds") + "Z" if value else None


@router.get("/security")
def overview(
    user: User = Depends(current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
):
    factor = db.get(Factor, user.id)
    enabled = bool(factor and factor.setup_expires is None)
    sessions = db.scalars(
        select(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.expires_at > utc_now())
        .order_by(AuthSession.id.desc())
    )
    events = db.scalars(
        select(SecurityEvent)
        .where(SecurityEvent.user_id == user.id)
        .order_by(SecurityEvent.id.desc())
        .limit(20)
    )
    return dict(
        verified=stamp(user.email_verified_at),
        verification_channel=user.email_channel or "local",
        two_factor=enabled,
        remaining=len(factor.recoveries) if enabled else 0,
        sessions=[
            dict(
                id=s.id,
                device=s.device or "Earlier session",
                created=stamp(s.created_at),
                expires=stamp(s.expires_at),
                current=s.token_hash == session_hash(credentials),
            )
            for s in sessions
        ],
        events=[dict(id=e.id, action=e.action, device=e.device, at=stamp(e.created_at)) for e in events],
    )


@router.delete("/sessions/others", status_code=204)
def sign_out_others(
    request: Request,
    user: User = Depends(current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
):
    revoke(db, user, session_hash(credentials))
    record(db, user, request, "Other sessions signed out")
    db.commit()


@router.delete("/sessions/{session_id}", status_code=204)
def remove_session(
    session_id: int,
    request: Request,
    user: User = Depends(current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
):
    result = db.execute(
        delete(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.id == session_id,
            AuthSession.token_hash != session_hash(credentials),
        )
    )
    if not result.rowcount:
        raise HTTPException(404, "Other session not found.")
    record(db, user, request, "Device signed out")
    db.commit()


@router.post("/factor/setup")
def setup(
    data: Challenge,
    request: Request,
    user: User = Depends(current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
):
    authorize(db, user, credentials, request, data.password)
    factor = db.get(Factor, user.id, with_for_update=True)
    if factor and factor.setup_expires is None:
        raise HTTPException(409, "Two-factor authentication is already enabled.")
    secret = pyotp.random_base32()
    if not factor:
        factor = Factor(user_id=user.id)
        db.add(factor)
    factor.encrypted_secret = Fernet(mail.key()).encrypt(secret.encode()).decode()
    factor.setup_expires, factor.recoveries = utc_now() + timedelta(minutes=10), []
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Arthora")
    image = qrcode.make(uri, image_factory=SvgPathImage).to_string()
    record(db, user, request, "Authenticator setup started")
    db.commit()
    return dict(secret=secret, qr="data:image/svg+xml;base64," + base64.b64encode(image).decode())


@router.post("/factor/enable")
def enable(
    data: Challenge,
    request: Request,
    user: User = Depends(current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
):
    authorize(db, user, credentials, request, data.password)
    factor = db.get(Factor, user.id, with_for_update=True)
    if not factor or not factor.setup_expires or factor.setup_expires <= utc_now():
        raise HTTPException(400, "Start authenticator setup again.")
    factor.setup_expires = None
    if not check_factor(factor, data.factor_code):
        raise HTTPException(400, "Invalid authenticator code.")
    codes = [secrets.token_hex(8).upper() for _ in range(8)]
    factor.recoveries = [token_digest(code) for code in codes]
    revoke(db, user, session_hash(credentials))
    record(db, user, request, "Two-factor authentication enabled")
    db.commit()
    return {"codes": codes}


@router.post("/factor/disable", status_code=204)
def disable(
    data: Challenge,
    request: Request,
    user: User = Depends(current_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_db),
):
    authorize(db, user, credentials, request, data.password)
    factor = db.get(Factor, user.id, with_for_update=True)
    if not check_factor(factor, data.factor_code):
        raise HTTPException(400, "Enter a fresh authenticator or recovery code.")
    db.delete(factor)
    revoke(db, user, session_hash(credentials))
    record(db, user, request, "Two-factor authentication disabled")
    db.commit()
