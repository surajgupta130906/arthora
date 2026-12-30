"""Reconciled cash movements and today's open items have different time bases."""
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select

from app.core.dates import business_today
from app.modules.finance.models import FinancialAccount, Transaction
from app.modules.finance.service import active_transactions, get_budget_items, get_expected_payments


def cash_report(db, org_id: int, start: date, end: date, account_id: int | None = None):
    today = business_today()
    if start > end or end > today:
        raise HTTPException(422, "Choose a date range ending on or before today.")
    accounts = db.scalars(select(FinancialAccount).where(
        FinancialAccount.organization_id == org_id).order_by(FinancialAccount.id)).all()
    selected = {a.id: a for a in accounts if account_id is None or a.id == account_id}
    if account_id is not None and not selected:
        raise HTTPException(404, "Account not found.")
    totals = dict.fromkeys(["opening", "introduced", "received", "spent", "corrections"], Decimal(0))
    for a in selected.values():
        if a.opening_date <= end:
            totals["opening" if a.opening_date <= start else "introduced"] += a.opening_balance
    entries, categories = [], {}
    movements = active_transactions(org_id, include_adjustments=True).where(
        Transaction.transaction_date <= end,
        Transaction.account_id.in_(selected.keys())).order_by(Transaction.transaction_date, Transaction.id)
    for t in db.scalars(movements):
        account = selected[t.account_id]
        if t.transaction_date < account.opening_date:
            continue
        signed = t.amount if t.transaction_type == "inflow" else -t.amount
        if t.transaction_date < start:
            totals["opening"] += signed
            continue
        kind = "corrections" if t.is_adjustment else "received" if signed > 0 else "spent"
        totals[kind] += signed if t.is_adjustment else t.amount
        if not t.is_adjustment:
            group = categories.setdefault(t.category, {"received": Decimal(0), "spent": Decimal(0)})
            group[kind] += t.amount
        entries.append(dict(id=t.id, account=account.name, account_id=account.id, date=t.transaction_date,
                            kind=kind, category=t.category, description=t.description or "", amount=str(signed)))
    totals["net"] = totals["received"] - totals["spent"]
    totals["closing"] = totals["opening"] + totals["introduced"] + totals["net"] + totals["corrections"]
    return dict(as_of=today, start=start, end=end, accounts=[
        dict(id=a.id, name=a.name, active=a.is_active, opened=a.opening_date) for a in accounts],
        totals={k: str(v) for k, v in totals.items()}, entries=entries,
        categories=[dict(category=k, received=str(v["received"]), spent=str(v["spent"]))
                    for k, v in sorted(categories.items(), key=lambda item: -item[1]["spent"])])


def open_items(db, org_id: int):
    today = business_today()
    items = []
    for kind, records, status in (("receivable", get_expected_payments(db, org_id), "pending"),
                                  ("payable", get_budget_items(db, org_id), "planned")):
        for row in records:
            if row.status != status or row.remaining_amount <= 0:
                continue
            late = (today - row.due_date).days
            bucket = "Upcoming" if late < 0 else "Due today" if late == 0 else (
                "1–30 days" if late <= 30 else "31–60 days" if late <= 60 else "61+ days")
            items.append(dict(id=row.id, kind=kind, name=row.source_name if kind == "receivable" else row.name,
                              due=row.due_date, days=late, bucket=bucket, amount=str(row.remaining_amount)))
    return {"as_of": today, "items": sorted(items, key=lambda x: (x["due"], x["id"]))}
