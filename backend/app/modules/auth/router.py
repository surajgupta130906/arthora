from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.auth.dependencies import bearer, current_user
from app.modules.auth.models import User, AuthSession
from app.modules.auth.security import hash_password, verify_password, issue_session, token_digest
from app.modules.organizations.models import Organization, Membership, MembershipRole

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


class Credentials(BaseModel):
    email: Annotated[str, Field(min_length=3, max_length=255)]
    password: Annotated[str, Field(min_length=12, max_length=128)]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if value.count("@") != 1 or any(c.isspace() for c in value):
            raise ValueError("Invalid email")
        local, domain = value.split("@")
        if not local or "." not in domain or domain.startswith(".") or domain.endswith("."):
            raise ValueError("Invalid email")
        return value


class Registration(Credentials):
    full_name: Annotated[str, Field(min_length=1, max_length=100)]
    organization_name: Annotated[str, Field(min_length=1, max_length=150)]

    @field_validator("full_name", "organization_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Name must not be blank")
        return value.strip()


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime


@router.post("/register", response_model=TokenResponse, status_code=201)
def register(data: Registration, db: Session = Depends(get_db)):
    user = User(email=data.email, full_name=data.full_name.strip(),
                password_hash=hash_password(data.password), is_active=True)
    org = Organization(name=data.organization_name.strip(), currency="INR",
                       timezone="Asia/Kolkata", is_active=True)
    try:
        db.add_all([user, org])
        db.flush()
        db.add(Membership(user_id=user.id, organization_id=org.id, role=MembershipRole.OWNER))
        token, expires = issue_session(db, user.id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unable to register with this email")
    return TokenResponse(access_token=token, expires_at=expires)


@router.post("/login", response_model=TokenResponse)
def login(data: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email))
    if not user or not user.is_active or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    token, expires = issue_session(db, user.id)
    db.commit()
    return TokenResponse(access_token=token, expires_at=expires)


@router.post("/logout", status_code=204)
def logout(user: User = Depends(current_user),
           credentials: HTTPAuthorizationCredentials = Depends(bearer),
           db: Session = Depends(get_db)):
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id,
                                        AuthSession.token_hash == token_digest(credentials.credentials)))
    db.commit()


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    memberships = db.execute(select(Membership, Organization).join(
        Organization, Organization.id == Membership.organization_id).where(
        Membership.user_id == user.id, Organization.is_active.is_(True))).all()
    return {"id": user.id, "email": user.email, "full_name": user.full_name,
            "workspaces": [{"id": org.id, "name": org.name, "role": member.role.value}
                           for member, org in memberships]}
