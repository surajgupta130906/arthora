"""Explicitly mark the public fictional demo organization."""
from alembic import op
import sqlalchemy as sa

revision = "91ba5082c733"
down_revision = "763a4cd9f210"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("organizations", sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.text("0")))
    # Only adopt the seeded demo if it has no real workspace memberships.
    op.execute(sa.text(
        "UPDATE organizations SET is_demo = 1 WHERE name = 'Sharma Enterprises — Demo' "
        "AND id NOT IN (SELECT organization_id FROM memberships)"
    ))


def downgrade():
    op.drop_column("organizations", "is_demo")
