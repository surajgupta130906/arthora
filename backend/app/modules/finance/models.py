from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    String,
    Boolean,
    Date,
    DateTime,
    Numeric,
    ForeignKey,
    ForeignKeyConstraint,
    UniqueConstraint,
    CheckConstraint,
    Index,
    func,
)
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class FinancialAccount(Base):

    __tablename__ = "financial_accounts"

    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "id",
            name="uq_financial_account_org_id"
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
        String(100),
        nullable=False
    )

    account_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    opening_balance: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False,
        server_default="0"
    )

    opening_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="1"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )


# Settlement keys are canonical UUID strings. A reserved prefix plus a UUID
# without hyphens fits the same 36-character key and cannot collide with one.
ADJUSTMENT_PREFIX = "adj:"


class Transaction(Base):

    __tablename__ = "transactions"

    __table_args__ = (
        UniqueConstraint("organization_id", "posting_key", name="uq_tx_posting"),
        ForeignKeyConstraint(
            ["organization_id", "account_id"],
            [
                "financial_accounts.organization_id",
                "financial_accounts.id"
            ],
            ondelete="RESTRICT"
        ),
        CheckConstraint(
            "amount > 0",
            name="ck_transaction_positive_amount"
        ),
        CheckConstraint(
            "transaction_type IN ('inflow', 'outflow')",
            name="ck_transaction_type"
        ),
        Index(
            "ix_transactions_org_date",
            "organization_id",
            "transaction_date"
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

    account_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False
    )

    budget_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("budget_items.id", name="fk_tx_budget_id", ondelete="RESTRICT"))
    payment_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("expected_payments.id", name="fk_tx_payment_id", ondelete="RESTRICT"))
    reversed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    posting_key: Mapped[str | None] = mapped_column(String(36))

    @hybrid_property
    def is_adjustment(self):
        return (self.posting_key or "").startswith(ADJUSTMENT_PREFIX)

    @is_adjustment.inplace.expression
    @classmethod
    def _adjustment_expression(cls):
        return cls.posting_key.is_not(None) & cls.posting_key.startswith(ADJUSTMENT_PREFIX)


    transaction_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False
    )

    category: Mapped[str] = mapped_column(
        String(100),
        nullable=False
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    transaction_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )


class ExpectedPayment(Base):

    __tablename__ = "expected_payments"

    __table_args__ = (
        CheckConstraint(
            "amount > 0",
            name="ck_expected_payment_amount"
        ),
        CheckConstraint(
            "status IN ('pending', 'received', 'cancelled')",
            name="ck_expected_payment_status"
        ),
        Index(
            "ix_expected_payments_org_due",
            "organization_id",
            "expected_date"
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

    source_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    source_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(19, 4),
        nullable=False
    )

    due_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    expected_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    issued_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    received_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    settled_amount: Mapped[Decimal] = mapped_column(
        Numeric(19, 4), nullable=False, server_default="0", default=Decimal("0")
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default="pending"
    )

    notes: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    @property
    def remaining_amount(self) -> Decimal:
        return self.amount - self.settled_amount if self.status == "pending" else Decimal(0)


class WorkspaceCategory(Base):
    __tablename__ = "workspace_categories"
    __table_args__ = (
        UniqueConstraint("organization_id", "movement", "name_key", name="uq_workspace_category"),
        CheckConstraint("movement IN ('inflow','outflow')", name="ck_category_movement"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    organization_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    movement: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    name_key: Mapped[str] = mapped_column(
        String(300).with_variant(String(300, collation="utf8mb4_bin"), "mysql"), nullable=False)
