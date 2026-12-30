"""Keep account-scoped statement references separate from settlement keys."""
from alembic import op
import sqlalchemy as sa

revision = "d604f8ab72c1"
down_revision = "c518af09e326"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("statement_links",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.BigInteger, nullable=False),
        sa.Column("account_id", sa.BigInteger, nullable=False),
        sa.Column("reference_key", sa.String(64), nullable=False),
        sa.Column("transaction_id", sa.BigInteger, nullable=True),
        sa.ForeignKeyConstraint(["organization_id", "account_id"],
                                ["financial_accounts.organization_id", "financial_accounts.id"],
                                name="fk_statement_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["transaction_id"], ["transactions.id"],
                                name="fk_statement_transaction", ondelete="SET NULL"),
        sa.UniqueConstraint("organization_id", "account_id", "reference_key", name="uq_statement_reference"),
        sa.UniqueConstraint("transaction_id", name="uq_statement_transaction"))


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM statement_links LIMIT 1")).first():
        raise RuntimeError("Preserve statement reference history before downgrade.")
    op.drop_table("statement_links")
