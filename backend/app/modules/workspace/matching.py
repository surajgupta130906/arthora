"""Reconcile a posted transaction without posting cash a second time."""
import json
from decimal import Decimal
from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.dates import business_today
from app.modules.finance.models import ExpectedPayment, Transaction
from app.modules.budgets.models import BudgetItem
from .history import snapshot


def check_transaction(tx):
    if tx.reversed or tx.posting_key or tx.payment_id or tx.budget_id or tx.transaction_date > business_today():
        raise HTTPException(409, "Choose an unlinked, posted transaction. Refresh your transactions and try again.")


def same_category(a, b):
    # Match the category grouping used by the monthly variance report.
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()


def unavailable_reason(tx, parent, latest):
    """Explain the same constraints used during locked confirmation."""
    receipt = isinstance(parent, ExpectedPayment)
    if tx.transaction_type != ("inflow" if receipt else "outflow"):
        return "Wrong transaction direction."
    if parent.status == "cancelled":
        return "This record was cancelled or voided."
    if receipt and parent.issued_date and tx.transaction_date < parent.issued_date:
        return f"Transaction predates the invoice issued on {parent.issued_date}."
    if parent.status == ("received" if receipt else "paid"):
        if parent.settled_amount or latest is not None:
            return "Already settled and linked to a transaction."
        if tx.amount != (parent.amount if receipt else parent.planned_amount):
            return "Historical records require an exact amount."
        if receipt and parent.received_date != tx.transaction_date:
            return "The recorded receipt date must match the transaction date."
    elif parent.status == ("pending" if receipt else "planned"):
        if tx.amount > parent.remaining_amount:
            if receipt or not parent.is_recurring:
                return "The transaction exceeds the amount still due."
            if not same_category(tx.category, parent.category):
                return "Over-budget expenses must match the monthly budget category."
            if not parent.due_date.replace(day=1) <= tx.transaction_date <= parent.due_date:
                return "Over-budget expenses must be in the budget month, on or before the due date."
            if parent.settled_amount + tx.amount >= Decimal("1e15"):
                return "The total exceeds the supported payment amount."
        if latest and tx.transaction_date < latest:
            return f"Transaction predates the last instalment on {latest}."
    else:
        return "This record is closed."
    return None


def describe(parent):
    receipt = isinstance(parent, ExpectedPayment)
    return {"id": parent.id, "name": parent.source_name if receipt else parent.name,
            "category": None if receipt else parent.category, "due_date": parent.due_date,
            "total": parent.amount if receipt else parent.planned_amount,
            "prior": parent.settled_amount, "status": parent.status}


def match_preview(tx, parent, latest):
    if unavailable_reason(tx, parent, latest):
        return None
    info = describe(parent)
    total = info["total"]
    historical = parent.status in ("received", "paid")
    left = total - parent.settled_amount - tx.amount
    state = [snapshot(tx), snapshot(parent), latest]
    return {
        **info, "remaining": max(Decimal(0), left), "over_budget": max(Decimal(0), -left),
        "historical": historical, "partial": left > 0,
        "snapshot": sha256(json.dumps(state, default=str, sort_keys=True).encode()).hexdigest(),
    }


def candidates(db, org_id, tx):
    check_transaction(tx)
    receipt = tx.transaction_type == "inflow"
    model = ExpectedPayment if receipt else BudgetItem
    link = Transaction.payment_id if receipt else Transaction.budget_id
    latest = select(link.label("source_id"), func.max(Transaction.transaction_date).label("last_date")).where(
        Transaction.organization_id == org_id, Transaction.reversed.is_(False),
        link.is_not(None)).group_by(link).subquery()
    rows = db.execute(select(model, latest.c.last_date).outerjoin(latest, latest.c.source_id == model.id)
                      .where(model.organization_id == org_id).order_by(model.due_date, model.id))
    choices, unavailable = [], []
    for parent, last in rows:
        item = match_preview(tx, parent, last)
        if item:
            choices.append(item)
        else:
            unavailable.append({**describe(parent), "outstanding": parent.remaining_amount,
                                "reason": unavailable_reason(tx, parent, last)})
    # Suggest close matches first, but never infer a link from name or amount.
    choices.sort(key=lambda item: (
        not receipt and not same_category(item["category"], tx.category),
        bool(item["over_budget"]),
        item["partial"], abs((item["due_date"] - tx.transaction_date).days), item["id"]))
    return {"transaction": {"amount": str(tx.amount), "date": tx.transaction_date,
                            "category": tx.category, "account_id": tx.account_id,
                            "description": tx.description, "type": tx.transaction_type},
            "choices": choices, "unavailable": unavailable}
