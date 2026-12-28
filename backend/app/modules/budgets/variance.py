"""Calendar-month comparison. Commitments and cash use different dates."""
from calendar import monthrange
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dates import business_today
from app.modules.budgets.models import BudgetItem
from app.modules.finance.models import Transaction
from app.modules.finance.service import active_transactions


def monthly_variance(db: Session, org_id: int, month: str | None = None) -> dict:
    today = business_today()
    try:
        start = date.fromisoformat(f"{month}-01") if month is not None else today.replace(day=1)
        if start.year < 1000 or (month is not None and month != start.isoformat()[:7]):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(422, "Choose a calendar month in YYYY-MM format.") from exc
    end = start.replace(day=monthrange(start.year, start.month)[1])
    categories = {}

    def category(name):
        label = " ".join(name.split())
        return categories.setdefault(label.casefold(), {
            "category": label, "budget": Decimal(0), "spent": Decimal(0), "outstanding": Decimal(0),
        })

    for bill in db.scalars(select(BudgetItem).where(
        BudgetItem.organization_id == org_id, BudgetItem.status != "cancelled",
        BudgetItem.due_date.between(start, end)
    ).order_by(BudgetItem.id)):
        row = category(bill.category)
        row["budget"] += bill.planned_amount
        row["outstanding"] += bill.remaining_amount

    # Only active ledger entries are evidence of actual spending. Do not add
    # the amount on a paid bill again, even if it was imported as history.
    expenses = active_transactions(org_id).where(
        Transaction.transaction_type == "outflow",
        Transaction.transaction_date.between(start, min(end, today))
    ).with_only_columns(Transaction.category, Transaction.amount).order_by(Transaction.id)
    for name, amount in db.execute(expenses):
        category(name)["spent"] += amount

    rows = list(categories.values())
    for row in rows:
        row["variance"] = row["budget"] - row["spent"]
    rows.sort(key=lambda row: (row["variance"], row["category"].casefold()))
    totals = {key: sum((row[key] for row in rows), Decimal(0))
              for key in ("budget", "spent", "outstanding", "variance")}
    return {"month": start.isoformat()[:7], "as_of": today, "categories": rows, **totals}
