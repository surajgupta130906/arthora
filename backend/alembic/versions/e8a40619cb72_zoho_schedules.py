"""Store optional read-only Zoho check schedules and summary counts."""
from alembic import op
import sqlalchemy as sa

revision = "e8a40619cb72"
down_revision = "d604f8ab72c1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("zoho_schedules",
        sa.Column("account_id", sa.BigInteger, primary_key=True, autoincrement=False),
        sa.Column("organization_id", sa.BigInteger, nullable=False),
        sa.Column("owner_id", sa.BigInteger, nullable=False),
        sa.Column("route_key", sa.String(64), nullable=False),
        sa.Column("hours", sa.Integer, nullable=False),
        sa.Column("days", sa.Integer, nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("next_at", sa.DateTime, nullable=True),
        sa.Column("lease_until", sa.DateTime, nullable=True),
        sa.Column("last_success", sa.DateTime, nullable=True),
        sa.Column("failures", sa.Integer, nullable=False),
        sa.Column("recent", sa.JSON, nullable=False),
        sa.ForeignKeyConstraint(["organization_id", "account_id"],
                                ["financial_accounts.organization_id", "financial_accounts.id"],
                                name="fk_zoho_schedule_account", ondelete="CASCADE"))
    op.create_index("ix_zoho_schedule_due", "zoho_schedules", ["next_at"])


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM zoho_schedules LIMIT 1")).first():
        raise RuntimeError("Preserve Zoho schedules and monitoring history before downgrading.")
    op.drop_table("zoho_schedules")
