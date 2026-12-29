"""Explicitly fictional intelligence for the public demo workspace."""
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache

from app.modules.forecasting.engine import FinancialEvent
from app.modules.intelligence.liquidity import simulate_liquidity
from .impact import payment_impacts
from app.modules.intelligence.payments import Invoice, synthetic_invoices, train_delay_model


@lru_cache(maxsize=2)
def demo_model(today: date):
    start = today - timedelta(days=450)
    history = synthetic_invoices(start)
    model, metrics = train_delay_model(history, start + timedelta(days=270))
    return model, [replace(i, id=-i.id) for i in history], metrics


def demo_intelligence(today: date, opening: Decimal, events: list[FinancialEvent],
                      payments: list) -> dict:
    model, history, metrics = demo_model(today)
    predictions = []
    for payment in payments:
        if payment.status != "pending":
            continue
        # The preview schema has no issue date. This assumption is demo-only.
        issued = min(today, payment.due_date - timedelta(days=30))
        invoice = Invoice(payment.id, payment.source_name, issued,
                          payment.due_date, payment.amount)
        score = model.predict(invoice, history, today)
        if invoice.due < today:
            score["late_probability"] = 1.0
        predictions.append(score)
    due_dates = {p.id: p.due_date for p in payments}
    risks = {p["payment_id"]: (p["late_probability"], p["estimated_days_if_late"])
             for p in predictions}
    return {
        "data_source": "fictional synthetic payment history",
        "evaluation": metrics,
        "payments": predictions,
        "impacts": payment_impacts(opening, events, predictions, due_dates, today),
        "liquidity": simulate_liquidity(opening, events, risks, simulations=500, as_of=today,
            due_dates=due_dates),
    }
