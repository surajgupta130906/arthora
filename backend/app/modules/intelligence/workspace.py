"""Workspace-scoped analytics, versioned training and prospective evaluation."""
from dataclasses import asdict
from datetime import date
from hashlib import sha256
import json
from statistics import mean

from sqlalchemy import select

from app.modules.finance.service import get_expected_payments, get_transactions
from app.modules.forecasting.router import build_forecast_events
from app.modules.intelligence.analytics import spending_analytics
from .joint import analyse_receipts, stress_cases
from .models import RiskModel, RiskPrediction
from .payments import VERSION, DelayModel, Invoice, customer_key, train_delay_model


def workspace_analytics(db, org_id: int):
    records = [{"id": t.id, "date": t.transaction_date, "category": t.category, "amount": t.amount}
               for t in get_transactions(db, org_id) if t.transaction_type == "outflow"]
    return spending_analytics(records)


def digest(value):
    return sha256(json.dumps(value, default=str, separators=(",", ":")).encode()).hexdigest()


def invoice_key(item):
    return digest([item.id, customer_key(item.customer), item.issued, item.due, str(item.amount.normalize())])


def prepare(payments, today):
    history, pending = [], []
    excluded = {"missing_dates": 0, "invalid": 0, "future": 0}
    for p in payments:
        if p.status not in ("received", "pending"):
            continue
        paid = p.received_date if p.status == "received" else None
        if not p.issued_date or (p.status == "received" and not paid):
            excluded["missing_dates"] += 1
        elif p.issued_date > today or (paid and paid > today):
            excluded["future"] += 1
        else:
            try:
                item = Invoice(p.id, p.source_name, p.issued_date, p.due_date, p.amount, paid)
            except ValueError:
                excluded["invalid"] += 1
                continue
            (history if paid else pending).append(item)
    history.sort(key=lambda i: (i.issued, i.id))
    return history, pending, excluded


def monitor(observations, history, pending, today=None):
    # Match immutable terms. A correction, removal or reversal cannot create a false outcome.
    known = {invoice_key(i): i for i in history}
    open_keys = {invoice_key(i): i for i in pending}
    overdue_errors, overdue_baseline = [], []
    errors, baseline, days = [], [], []
    waiting = 0
    for entry in observations:
        if entry.invoice_key in open_keys:
            waiting += 1
            # A forecast saved on/before the due date can already be checked
            # for lateness. The duration stays unknown until full settlement.
            due = open_keys[entry.invoice_key].due
            if today and entry.predicted_on <= due < today:
                overdue_errors.append((entry.prediction["late_probability"] - 1) ** 2)
                overdue_baseline.append((entry.prediction["baseline_probability"] - 1) ** 2)
            continue
        item = known.get(entry.invoice_key)
        if not item or item.paid <= entry.predicted_on:
            continue
        late = item.paid > item.due
        score = entry.prediction
        errors.append((score["late_probability"] - late) ** 2)
        baseline.append((score["baseline_probability"] - late) ** 2)
        if late:
            days.append(abs(score["estimated_days_if_late"] - (item.paid - item.due).days))
    return {
        "evaluated": len(errors), "waiting": waiting, "excluded": len(observations) - waiting - len(errors),
        "overdue": len(overdue_errors),
        "including_overdue_brier": mean(errors + overdue_errors) if errors or overdue_errors else None,
        "including_overdue_baseline": mean(baseline + overdue_baseline) if errors or overdue_errors else None,
        "brier": mean(errors) if errors else None, "baseline_brier": mean(baseline) if baseline else None,
        "late_days_mae": mean(days) if days else None,
        "review": len(errors) >= 20 and mean(errors) > mean(baseline),
    }


def workspace_risk(db, org_id: int, today: date, *, save=False, preview_only=False):
    """A missing registry can disable tracking without disabling live estimates."""
    if preview_only:
        save = False
    payments = get_expected_payments(db, org_id)
    history, pending, excluded = prepare(payments, today)
    quality = {"excluded": excluded, "history_count": len(history), "scored": len(pending),
               "pending": sum(p.status == "pending" for p in payments)}
    observations, record = [], None
    fingerprint = digest([VERSION, [(invoice_key(i), i.paid) for i in history]])
    if not preview_only:
        observations = db.scalars(select(RiskPrediction).where(RiskPrediction.organization_id == org_id)).all()
        record = db.scalar(select(RiskModel).where(
            RiskModel.organization_id == org_id, RiskModel.fingerprint == fingerprint))
    reused = record is not None
    if record:
        model, metrics = DelayModel(**record.parameters), record.evaluation
    else:
        try:
            if len(history) < 30:
                raise ValueError("At least 30 dated historical payments are required.")
            model, metrics = train_delay_model(history, history[len(history) * 4 // 5].issued)
        except ValueError as error:
            fixed = stress_cases(*build_forecast_events(db, org_id), {}) if quality["pending"] >= 2 else None
            return {"status": "insufficient_data", "joint": fixed, "reason": str(error), "history_count": len(history),
                    "quality": quality, "monitoring": None if preview_only else monitor(observations, history, pending, today)}
        if save:
            record = RiskModel(organization_id=org_id, fingerprint=fingerprint, trained_on=today,
                               parameters=asdict(model), evaluation=metrics)
            db.add(record)
            db.flush()
    predictions, due_dates = [], {}
    saved = {row.invoice_key for row in observations}
    for item, score in zip(pending, model.predict_pending(pending, history), strict=True):
        if item.due < today:
            score["late_probability"] = 1.0
        elif save and invoice_key(item) not in saved:
            entry = RiskPrediction(organization_id=org_id, model_id=record.id,
                                   invoice_key=invoice_key(item), predicted_on=today, prediction=score)
            observations.append(entry)
            db.add(entry)
        predictions.append(score)
        due_dates[item.id] = item.due
    opening, events = build_forecast_events(db, org_id)
    result = {
        "status": "estimated", "evaluation": metrics, "payments": predictions, "quality": quality,
        "registry": {"id": record.id if record else None, "trained_on": record.trained_on if record else None,
                     "version": VERSION, "reused": reused},
        "monitoring": None if preview_only else monitor(observations, history, pending, today),
        **analyse_receipts(opening, events, predictions, due_dates, today),
        "limitations": "Only settled invoices train the model. Customer history is measured before issue. "
                       "Missing dates use the scheduled cash flow. Unpaid invoices may behave differently.",
    }
    if save:
        db.commit()
    return result
