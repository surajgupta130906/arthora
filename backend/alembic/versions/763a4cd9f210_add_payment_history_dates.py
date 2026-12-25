"""Store invoice issue and receipt dates for historical modeling."""
from alembic import op
import sqlalchemy as sa

revision = "763a4cd9f210"
down_revision = "54c980e21d31"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("expected_payments", sa.Column("issued_date", sa.Date(), nullable=True))
    op.add_column("expected_payments", sa.Column("received_date", sa.Date(), nullable=True))


def downgrade():
    op.drop_column("expected_payments", "received_date")
    op.drop_column("expected_payments", "issued_date")
