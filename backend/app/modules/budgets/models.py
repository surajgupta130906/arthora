from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    JSON, Integer, UniqueConstraint,
    String,
    Numeric,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    CheckConstraint,
    Index,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class BudgetItem(Base):

    __tablename__ = "budget_items"

    __table_args__ = (
        UniqueConstraint("series_id", "series_month", name="uq_series_month"),
        CheckConstraint(
            "planned_amount > 0",
            name="ck_budget_positive_amount"
        ),
        CheckConstraint(
            "priority IN ('critical', 'high', 'normal', 'optional')",
            name="ck_budget_priority"
        ),
        CheckConstraint(
            "status IN ('planned', 'paid', 'cancelled')",
            name="ck_budget_status"
        ),
        Index(
            "ix_budget_items_org_due",
            "organization_id",
            "due_date"
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True
    )

    organization_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False
    )

    series_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("bill_series.id", name="fk_bill_series"))
    series_month: Mapped[date | None] = mapped_column(Date)

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    category: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    planned_amount: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False
    )

    due_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    priority: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="normal"
    )

    is_recurring: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="0"
    )

    settled_amount: Mapped[Decimal] = mapped_column(
        Numeric(19, 4), nullable=False, server_default="0", default=Decimal("0")
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="planned"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    @property
    def remaining_amount(self) -> Decimal:
        return self.planned_amount - self.settled_amount if self.status == "planned" else Decimal(0)


class BillSeries(Base):
    __tablename__ = "bill_series"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    organization_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.id"), index=True)
    template: Mapped[dict] = mapped_column(JSON)
    next_month: Mapped[date] = mapped_column(Date)
    rolling: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)


class WorkspaceEvent(Base):
    __tablename__ = "workspace_events"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", "dedup", name="uq_member_event"),
        Index("ix_event_org_id", "organization_id", "id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.id"))
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(64))
    detail: Mapped[dict] = mapped_column(JSON)
    dedup: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
