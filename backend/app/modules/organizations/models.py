from __future__ import annotations
from typing import TYPE_CHECKING

from datetime import datetime
from enum import Enum as PythonEnum

from sqlalchemy import (
    BigInteger,
    String,
    CHAR,
    Boolean,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    Enum,
    func
)

#from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.modules.auth.models import User

class Organization(Base):

    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    industry: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    currency: Mapped[str] = mapped_column(
        CHAR(3),
        nullable=False,
        server_default="INR"
    )

    timezone: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        server_default="Asia/Kolkata"
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="1"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now()
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )

    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")

    memberships: Mapped[list[Membership]] = relationship(
        back_populates="organization",
        passive_deletes="all"
    )


class MembershipRole(str, PythonEnum):

    OWNER = "owner"
    ACCOUNTANT = "accountant"
    MANAGER = "manager"
    VIEWER = "viewer"


class Membership(Base):

    __tablename__ = "memberships"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "organization_id",
            name="uq_membership_user_organization"
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False
    )

    organization_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(
            "organizations.id",
            ondelete="RESTRICT"
        ),
        nullable=False,
        index=True
    )

    role: Mapped[MembershipRole] = mapped_column(
        Enum(
            MembershipRole,
            values_callable=lambda roles: [
                role.value for role in roles
            ]
        ),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        server_default=func.now()
    )

    user: Mapped[User] = relationship(
        back_populates="memberships"
    )

    organization: Mapped[Organization] = relationship(
        back_populates="memberships"
    )
