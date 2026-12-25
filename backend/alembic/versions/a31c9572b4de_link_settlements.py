"""Link ledger postings to bills and receipts without replaying historical records."""
import sqlalchemy as sa
from alembic import op

revision = "a31c9572b4de"
down_revision = "91ba5082c733"
branch_labels = None
depends_on = None

sources = (("budget_id", "budget_items"), ("payment_id", "expected_payments"))


def upgrade():
    for field, table in sources:
        op.add_column(table, sa.Column("settled_amount", sa.Numeric(19, 4), nullable=False, server_default="0"))
        op.add_column("transactions", sa.Column(field, sa.BigInteger(), nullable=True))
        op.create_foreign_key("fk_tx_" + field, "transactions", table, [field], ["id"], ondelete="RESTRICT")
    op.add_column("transactions", sa.Column("posting_key", sa.String(36), nullable=True))
    op.create_unique_constraint("uq_tx_posting", "transactions", ["organization_id", "posting_key"])


def downgrade():
    # Losing these links would turn real instalments into untraceable manual rows.
    if op.get_context().as_sql or op.get_bind().scalar(sa.text(
        "SELECT COUNT(*) FROM transactions WHERE posting_key IS NOT NULL"
    )):
        raise RuntimeError("Downgrade requires an online database with no linked payments.")
    op.drop_constraint("uq_tx_posting", "transactions", type_="unique")
    op.drop_column("transactions", "posting_key")
    for field, table in reversed(sources):
        op.drop_constraint("fk_tx_" + field, "transactions", type_="foreignkey")
        op.drop_column("transactions", field)
        op.drop_column(table, "settled_amount")
