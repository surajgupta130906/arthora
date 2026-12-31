"""Separate local and SMTP verification, and defer new workspace creation."""

import sqlalchemy as sa
from alembic import op

revision = "6a2bf71ec908"
down_revision = "f71ac02e86bd"
branch_labels = None
depends_on = None


def upgrade():
    # NULL is deliberately not proof of real delivery, including for 7.1 users.
    op.add_column("users", sa.Column("email_channel", sa.String(8)))
    op.add_column("users", sa.Column("pending_workspace", sa.String(150)))
    op.add_column("users", sa.Column("pending_until", sa.DateTime))
    op.create_index("ix_users_pending_until", "users", ["pending_until"])
    op.add_column("auth_mail_codes", sa.Column("delivery_channel", sa.String(8)))


def downgrade():
    if (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT 1 FROM users WHERE pending_workspace IS NOT NULL OR email_verified_at IS NOT NULL LIMIT 1"
            )
        )
        .first()
    ):
        raise RuntimeError("Downgrade would lose verification provenance or pending registrations.")
    op.drop_column("auth_mail_codes", "delivery_channel")
    op.drop_index("ix_users_pending_until", table_name="users")
    for name in ("pending_until", "pending_workspace", "email_channel"):
        op.drop_column("users", name)
