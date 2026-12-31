"""Account verification, multi-factor authentication and security activity."""

import sqlalchemy as sa
from alembic import op

revision = "f71ac02e86bd"
down_revision = "e8a40619cb72"
branch_labels = None
depends_on = None


def user_key(primary=True):
    return sa.Column(
        "user_id",
        sa.BigInteger,
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=primary,
        autoincrement=False,
        nullable=False,
    )


def upgrade():
    op.add_column("auth_sessions", sa.Column("created_at", sa.DateTime))
    op.add_column("auth_sessions", sa.Column("device", sa.String(100)))
    op.create_table(
        "auth_mail_codes",
        user_key(),
        sa.Column("purpose", sa.String(12), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime, nullable=False, index=True),
        sa.Column("attempts", sa.Integer, nullable=False),
    )
    op.create_table(
        "auth_factors",
        user_key(),
        sa.Column("encrypted_secret", sa.String(255), nullable=False),
        sa.Column("setup_expires", sa.DateTime),
        sa.Column("last_step", sa.BigInteger),
        sa.Column("recoveries", sa.JSON, nullable=False),
    )
    op.create_table(
        "auth_events",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        user_key(False),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("device", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False, index=True),
    )
    op.create_index("ix_auth_events_user_id", "auth_events", ["user_id"])
    op.create_table(
        "auth_limits",
        sa.Column("bucket", sa.String(64), primary_key=True),
        sa.Column("hits", sa.Integer, nullable=False),
        sa.Column("expires_at", sa.DateTime, nullable=False, index=True),
    )


def downgrade():
    if any(
        op.get_bind().execute(sa.text(f"SELECT 1 FROM {t} LIMIT 1")).first()
        for t in ("auth_factors", "auth_events", "auth_mail_codes")
    ):
        raise RuntimeError("Preserve account security data before downgrade.")
    for table in ("auth_limits", "auth_events", "auth_factors", "auth_mail_codes"):
        op.drop_table(table)
    op.drop_column("auth_sessions", "device")
    op.drop_column("auth_sessions", "created_at")
