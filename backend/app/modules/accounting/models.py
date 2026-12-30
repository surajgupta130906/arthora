"""External references outlive deleted ledger entries to prevent silent replay."""
from sqlalchemy import BigInteger, ForeignKey, ForeignKeyConstraint, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class StatementLink(Base):
    __tablename__ = "statement_links"
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "account_id"],
                             ["financial_accounts.organization_id", "financial_accounts.id"],
                             name="fk_statement_account", ondelete="CASCADE"),
        UniqueConstraint("organization_id", "account_id", "reference_key", name="uq_statement_reference"),
        UniqueConstraint("transaction_id", name="uq_statement_transaction"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    organization_id: Mapped[int] = mapped_column(BigInteger)
    account_id: Mapped[int] = mapped_column(BigInteger)
    reference_key: Mapped[str] = mapped_column(String(64))
    transaction_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey(
        "transactions.id", name="fk_statement_transaction", ondelete="SET NULL"))
