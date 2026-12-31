from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.modules.auth.models import AuthSession, User
from app.modules.auth.security import token_digest, utc_now
from app.modules.organizations.models import Membership, MembershipRole, Organization

bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> User:
    if credentials:
        user = db.scalar(
            select(User)
            .join(AuthSession, AuthSession.user_id == User.id)
            .where(
                AuthSession.token_hash == token_digest(credentials.credentials),
                AuthSession.expires_at > utc_now(),
                func.coalesce(User.email_channel, "local") == settings.AUTH_MAIL_MODE,
                User.email_verified_at.is_not(None),
                User.is_active.is_(True),
            )
        )
        if user:
            return user
    raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})


def workspace_member(
    org_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Membership:
    member = db.scalar(
        select(Membership)
        .join(Organization)
        .where(
            Membership.organization_id == org_id,
            Membership.user_id == user.id,
            Organization.is_active.is_(True),
        )
    )
    if not member:
        raise HTTPException(404, "Workspace not found")
    return member


def writable_workspace(member: Membership = Depends(workspace_member)) -> Membership:
    if member.role == MembershipRole.VIEWER:
        raise HTTPException(403, "Write access required")
    return member
