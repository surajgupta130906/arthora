"""Workspace-scoped analytics and on-demand baseline model evaluation."""
from datetime import date, timedelta

from app.modules.finance.service import get_expected_payments, get_transactions
from app.modules.forecasting.router import build_forecast_events
from app.modules.intelligence.analytics import spending_analytics
from app.modules.intelligence.liquidity import simulate_liquidity
from app.modules.intelligence.payments import Invoice, train_delay_model


def workspace_analytics(db, org_id: int):
    records = [{"id": t.id, "date": t.transaction_date, "category": t.category, "amount": t.amount}
               for t in get_transactions(db, org_id) if t.transaction_type == "outflow"]
    return spending_analytics(records)


def workspace_risk(db, org_id: int, today: date):
    payments = get_expected_payments(db, org_id)
    history = []
    for p in payments:
        if p.issued_date and p.received_date and p.status == "received" and p.received_date <= today:
            history.append(Invoice(p.id, p.source_name, p.issued_date, p.due_date, p.amount, p.received_date))
    history.sort(key=lambda i: (i.issued, i.id))
    if len(history) < 30:
        return {"status": "insufficient_data", "reason": "At least 30 dated historical payments are required.",
                "history_count": len(history)}
    cutoff = history[int(len(history) * 0.8)].issued
    try:
        model, metrics = train_delay_model(history, cutoff)
    except ValueError as error:
        return {"status": "insufficient_data", "reason": str(error), "history_count": len(history)}
    predictions = []
    risks = {}
    for p in payments:
        if p.status != "pending" or not p.issued_date or p.issued_date > today:
            continue
        invoice = Invoice(p.id, p.source_name, p.issued_date, p.due_date, p.amount)
        prediction = model.predict(invoice, history, today)
        baseline_date = max(today, p.expected_date)
        elapsed = max(0, (baseline_date - p.due_date).days)
        if p.due_date < today:
            prediction["late_probability"] = 1.0
        risks[p.id] = (prediction["late_probability"],
                       max(1.0, min(90.0, prediction["estimated_days_if_late"] - elapsed)))
        predictions.append(prediction)
    opening, events = build_forecast_events(db, org_id)
    return {"status": "estimated", "evaluation": metrics, "payments": predictions,
            "liquidity": simulate_liquidity(opening, events, risks),
            "limitations": "Undated pending payments use their scheduled dates. Models use settled invoices only. "
                           "Delays are simulated independently. Validate on representative data before decisions."}
