"""Reconcile a posted transaction without posting cash a second time."""
import json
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


def match_preview(tx, parent, latest):
    """One eligibility rule for the picker and the locked confirmation."""
    receipt = isinstance(parent, ExpectedPayment)
    if tx.transaction_type != ("inflow" if receipt else "outflow"):
        return None
    if receipt and parent.issued_date and tx.transaction_date < parent.issued_date:
        return None
    total = parent.amount if receipt else parent.planned_amount
    historical = parent.status == ("received" if receipt else "paid")
    if historical:
        if parent.settled_amount or tx.amount != total or latest is not None:
            return None
        if receipt and tx.transaction_date != parent.received_date:
            return None
    elif parent.status == ("pending" if receipt else "planned"):
        if tx.amount > parent.remaining_amount or (latest and tx.transaction_date < latest):
            return None
    else:
        return None

    left = total - parent.settled_amount - tx.amount
    state = [snapshot(tx), snapshot(parent), latest]
    return {
        "id": parent.id, "name": parent.source_name if receipt else parent.name,
        "category": None if receipt else parent.category, "due_date": parent.due_date,
        "total": total, "prior": parent.settled_amount, "remaining": left,
        "historical": historical, "partial": bool(left),
        "snapshot": sha256(json.dumps(state, default=str, sort_keys=True).encode()).hexdigest(),
    }


def candidates(db, org_id, tx):
    check_transaction(tx)
    receipt = tx.transaction_type == "inflow"
    model = ExpectedPayment if receipt else BudgetItem
    link = Transaction.payment_id if receipt else Transaction.budget_id
    total = model.amount if receipt else model.planned_amount
    latest = select(link.label("source_id"), func.max(Transaction.transaction_date).label("last_date")).where(
        Transaction.organization_id == org_id, Transaction.reversed.is_(False),
        link.is_not(None)).group_by(link).subquery()
    rows = db.execute(select(model, latest.c.last_date).outerjoin(latest, latest.c.source_id == model.id)
                      .where(model.organization_id == org_id, model.status != "cancelled",
                             total - model.settled_amount >= tx.amount))
    choices = []
    for parent, last in rows:
        item = match_preview(tx, parent, last)
        if item:
            choices.append(item)
    # Suggest close matches first, but never infer a link from name or amount.
    choices.sort(key=lambda item: (
        not receipt and item["category"].strip().casefold() != tx.category.strip().casefold(),
        item["partial"], abs((item["due_date"] - tx.transaction_date).days), item["id"]))
    return {"transaction": {"amount": str(tx.amount), "date": tx.transaction_date,
                            "category": tx.category, "account_id": tx.account_id,
                            "description": tx.description, "type": tx.transaction_type},
            "choices": choices}
