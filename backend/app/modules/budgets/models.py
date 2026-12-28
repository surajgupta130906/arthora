from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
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
