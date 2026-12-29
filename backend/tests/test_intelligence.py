from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.modules.forecasting.engine import FinancialEvent
from app.modules.intelligence.analytics import spending_analytics
from app.modules.intelligence.demo import demo_intelligence
from app.modules.intelligence.liquidity import simulate_liquidity
from app.modules.intelligence.payments import BASELINE, CALIBRATED, SMOOTHED, VERSION, Invoice, features, synthetic_invoices, train_delay_model


def test_features_exclude_future_and_self():
    day = date(2026, 1, 10)
    old = Invoice(1, "A", day - timedelta(days=8), day - timedelta(days=4),
                  Decimal(100), day - timedelta(days=1))
    future = Invoice(2, "A", day - timedelta(days=3), day, Decimal(100), day + timedelta(days=4))
    current = Invoice(3, "A", day, day + timedelta(days=10), Decimal(200))
    result = features(current, [old, future, current], day)
    assert result["history_count"] == 1
    assert result["mean_delay"] == 3


def test_training_and_inference():
    start = date(2024, 1, 1)
    data = synthetic_invoices(start)
    model, metrics = train_delay_model(data, start + timedelta(days=270))
    assert metrics["train_count"] >= 20 and metrics["test_count"] > 0
    assert 0 <= metrics["brier"] <= 1
    current = Invoice(999, "Customer A", date(2025, 1, 1), date(2025, 2, 1), Decimal(1000))
    prediction = model.predict(current, data, current.issued)
    assert 0 <= prediction["late_probability"] <= 1
    assert 1 <= prediction["estimated_days_if_late"] <= 90


def test_liquidity_scenarios():
    day = date(2026, 1, 1)
    events = [FinancialEvent(1, "Receipt", day, Decimal(100), "inflow"),
              FinancialEvent(-1, "Rent", day + timedelta(days=1), Decimal(80), "outflow")]
    assert simulate_liquidity(Decimal(0), events, {}, simulations=100)["shortfall_probability"] == 0
    risk = simulate_liquidity(Decimal(0), events, {1: (1, 20)}, simulations=100)
    assert risk["shortfall_probability"] > 0.95
    assert risk == simulate_liquidity(Decimal(0), events, {1: (1, 20)}, simulations=100)
    with pytest.raises(ValueError):
        simulate_liquidity(Decimal(0), events, {9: (1, 20)})


def test_analytics():
    records = [{"id": i, "date": "2026-01-01", "category": "Rent", "amount": a}
               for i, a in enumerate([90, 95, 100, 105, 110, 1000])]
    result = spending_analytics(records)
    assert result["monthly"][0]["amount"] == 1500
    assert result["anomalies"][0]["id"] == 5
    assert spending_analytics([]) == {"monthly": [], "anomalies": []}


def test_demo_intelligence_uses_explicit_fictional_data():
    from types import SimpleNamespace
    day = date(2026, 12, 25)
    payment = SimpleNamespace(id=1, source_name="Customer A", status="pending",
                              due_date=day + timedelta(days=5), amount=Decimal(100))
    events = [FinancialEvent(1, "Customer A", payment.due_date, payment.amount, "inflow")]
    result = demo_intelligence(day, Decimal(50), events, [payment])
    assert "synthetic" in result["data_source"]
    assert result["payments"][0]["payment_id"] == 1
    assert 0 <= result["liquidity"]["shortfall_probability"] <= 1
    assert result["evaluation"]["selected_model"] in {BASELINE, SMOOTHED, VERSION, CALIBRATED}
