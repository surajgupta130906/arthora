"""Persist custom category suggestions independently from ledger records."""
import sqlalchemy as sa
from alembic import op

revision = "f63d128bd7a0"
down_revision = "a31c9572b4de"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "workspace_categories",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.BigInteger(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("movement", sa.String(10), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("name_key", sa.String(300).with_variant(sa.String(300, collation="utf8mb4_bin"), "mysql"), nullable=False),
        sa.UniqueConstraint("organization_id", "movement", "name_key", name="uq_workspace_category"),
        sa.CheckConstraint("movement IN ('inflow','outflow')", name="ck_category_movement"),
        mysql_charset="utf8mb4",
    )


def downgrade():
    op.drop_table("workspace_categories")
