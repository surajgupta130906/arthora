"""Versioned workspace risk models and prospective observations."""
from alembic import op
import sqlalchemy as sa

revision = "c518af09e326"
down_revision = "b5a15e04d701"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("risk_models",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.BigInteger, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("trained_on", sa.Date, nullable=False),
        sa.Column("parameters", sa.JSON, nullable=False),
        sa.Column("evaluation", sa.JSON, nullable=False),
        sa.UniqueConstraint("organization_id", "fingerprint", name="uq_risk_history"))
    op.create_table("risk_predictions",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("organization_id", sa.BigInteger, sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("model_id", sa.BigInteger, sa.ForeignKey("risk_models.id"), nullable=False),
        sa.Column("invoice_key", sa.String(64), nullable=False),
        sa.Column("predicted_on", sa.Date, nullable=False),
        sa.Column("prediction", sa.JSON, nullable=False),
        sa.UniqueConstraint("organization_id", "invoice_key", name="uq_risk_invoice"))


def downgrade():
    for table in ("risk_predictions", "risk_models"):
        if op.get_bind().execute(sa.text(f"SELECT 1 FROM {table} LIMIT 1")).first():
            raise RuntimeError("Back up and explicitly remove saved risk history before downgrade.")
    op.drop_table("risk_predictions")
    op.drop_table("risk_models")
