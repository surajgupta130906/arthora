"""Audited ledger corrections, approvals, alert receipts and monthly schedules."""
import sqlalchemy as sa
from alembic import op

revision = "b5a15e04d701"
down_revision = "f63d128bd7a0"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("bill_series",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.BigInteger, sa.ForeignKey("organizations.id"), nullable=False, index=True),
        sa.Column("template", sa.JSON, nullable=False),
        sa.Column("next_month", sa.Date, nullable=False),
        sa.Column("rolling", sa.Boolean, nullable=False),
        sa.Column("version", sa.Integer, nullable=False))
    op.create_table("workspace_events",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.BigInteger, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("user_id", sa.BigInteger, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("detail", sa.JSON, nullable=False),
        sa.Column("dedup", sa.String(100)),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("organization_id", "user_id", "dedup", name="uq_member_event"),
        mysql_charset="utf8mb4")
    op.create_index("ix_event_org_id", "workspace_events", ["organization_id", "id"])
    op.add_column("transactions", sa.Column("reversed", sa.Boolean, server_default="0", nullable=False))
    op.add_column("budget_items", sa.Column("series_id", sa.String(36)))
    op.add_column("budget_items", sa.Column("series_month", sa.Date))
    op.create_foreign_key("fk_bill_series", "budget_items", "bill_series", ["series_id"], ["id"])
    op.create_unique_constraint("uq_series_month", "budget_items", ["series_id", "series_month"])


def downgrade():
    bind = op.get_bind()
    for table in ("workspace_events", "bill_series", "transactions WHERE reversed = 1"):
        if bind.execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first():
            raise RuntimeError("Downgrade would lose financial history. Restore a verified backup instead.")
    op.drop_constraint("fk_bill_series", "budget_items", type_="foreignkey")
    op.drop_constraint("uq_series_month", "budget_items", type_="unique")
    op.drop_column("budget_items", "series_month")
    op.drop_column("budget_items", "series_id")
    op.drop_column("transactions", "reversed")
    op.drop_table("workspace_events")
    op.drop_table("bill_series")
