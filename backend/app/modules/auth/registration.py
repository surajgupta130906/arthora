"""Account activation and cleanup. Only 7.2 signups without workspaces can expire."""

from datetime import timedelta

from sqlalchemy import delete, select

from app.core.config import settings
from app.modules.organizations.models import Membership, MembershipRole, Organization

from .models import AuthSession, Factor, User
from .security import utc_now

PENDING_LIFETIME = timedelta(days=7)


def available(user):
    if user is None or not user.is_active:
        return False
    if user.pending_until and user.pending_until <= utc_now():
        return False
    # A local mailbox must never reset or verify an SMTP account.
    return user.email_channel != "smtp" or settings.AUTH_MAIL_MODE == "smtp"


def recoverable(user):
    # A test address may belong to someone else. Moving a workspace to SMTP
    # requires its existing password as well as access to the real inbox.
    return available(user) and (user.email_channel or "local") == settings.AUTH_MAIL_MODE


def verified(user):
    return user.email_verified_at is not None and (user.email_channel or "local") == settings.AUTH_MAIL_MODE


def activate(db, user):
    if verified(user):
        return
    if user.pending_workspace is not None:
        org = Organization(
            name=user.pending_workspace, currency="INR", timezone="Asia/Kolkata", is_active=True
        )
        db.add(org)
        db.flush()
        db.add(Membership(user_id=user.id, organization_id=org.id, role=MembershipRole.OWNER))
        user.pending_workspace = None
        user.pending_until = None
    user.email_verified_at = utc_now()
    user.email_channel = settings.AUTH_MAIL_MODE


def purge_pending(db):
    # Older users have neither pending field. Never remove established or linked users.
    conditions = [
        User.pending_until <= utc_now(),
        User.pending_workspace.is_not(None),
        User.email_verified_at.is_(None),
        ~select(Membership.id).where(Membership.user_id == User.id).exists(),
        ~select(Factor.user_id).where(Factor.user_id == User.id).exists(),
        ~select(AuthSession.id).where(AuthSession.user_id == User.id).exists(),
    ]
    return db.execute(delete(User).where(*conditions).execution_options(synchronize_session=False)).rowcount
