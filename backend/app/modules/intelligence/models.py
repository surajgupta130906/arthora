"""Immutable per-workspace parameter sets and first forecasts for outcome monitoring."""
from datetime import date

from sqlalchemy import BigInteger, Date, ForeignKey, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class RiskModel(Base):
    __tablename__ = "risk_models"
    __table_args__ = (UniqueConstraint("organization_id", "fingerprint", name="uq_risk_history"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    organization_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.id"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    trained_on: Mapped[date] = mapped_column(Date)
    parameters: Mapped[dict] = mapped_column(JSON)
    evaluation: Mapped[dict] = mapped_column(JSON)


class RiskPrediction(Base):
    __tablename__ = "risk_predictions"
    __table_args__ = (UniqueConstraint("organization_id", "invoice_key", name="uq_risk_invoice"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    organization_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.id"))
    model_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("risk_models.id"))
    invoice_key: Mapped[str] = mapped_column(String(64))
    predicted_on: Mapped[date] = mapped_column(Date)
    prediction: Mapped[dict] = mapped_column(JSON)
