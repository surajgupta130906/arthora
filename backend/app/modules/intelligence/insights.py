"""Cash activity and customer history for one business, as of its local date."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from app.modules.finance.service import get_expected_payments, get_transactions
from app.modules.intelligence.analytics import spending_analytics


def _totals():
    return {"inflow": Decimal(0), "outflow": Decimal(0), "count": 0}


def _add(group, transaction):
    group[transaction.transaction_type] += transaction.amount
    group["count"] += 1


def _period(transactions, today, days, width):
    start = today - timedelta(days=days - 1)
    previous_start = start - timedelta(days=days)
    current, previous = _totals(), _totals()
    categories = defaultdict(Decimal)
    buckets = []
    for offset in range(0, days, width):
        buckets.append({"start": start + timedelta(days=offset),
                        "end": start + timedelta(days=min(days, offset+width)-1), **_totals()})
    for row in transactions:
        day = row.transaction_date
        if day < previous_start:
            continue
        if day < start:
            _add(previous, row)
            continue
        _add(current, row)
        _add(buckets[(day-start).days // width], row)
        if row.transaction_type == "outflow":
            categories[row.category] += row.amount
    return {
        "period_start": start, "period_end": today,
        "previous_start": previous_start, "previous_end": start - timedelta(days=1),
        "current": current, "previous": previous, "buckets": buckets,
        "categories": [{"name": name, "amount": amount} for name, amount in categories.items()],
    }


def _receivables(payments, today):
    pending = []
    history = {}
    dated = 0
    for p in payments:
        if p.status == "pending":
            pending.append({
                "id": p.id, "name": p.source_name, "due": p.due_date, "expected": p.expected_date,
                "outstanding": p.remaining_amount, "days_until_due": (p.due_date - today).days,
                "can_estimate": bool(p.issued_date and p.issued_date <= today),
            })
        elif p.status == "received" and p.received_date and p.received_date <= today:
            if p.issued_date:
                dated += 1
            stats = history.setdefault(p.source_name, {"name": p.source_name, "paid": 0, "late": 0, "late_days": 0})
            stats["paid"] += 1
            delay = (p.received_date - p.due_date).days
            if delay > 0:
                stats["late"] += 1
                stats["late_days"] += delay
    pending.sort(key=lambda p: (p["due"], -p["outstanding"], p["id"]))
    return {
        "pending": pending, "dated_count": dated,
        "history": sorted(history.values(), key=lambda h: (-h["late"] / h["paid"], -h["paid"], h["name"])),
        "outstanding": sum((p["outstanding"] for p in pending), Decimal(0)),
        "overdue": sum((p["outstanding"] for p in pending if p["days_until_due"] < 0), Decimal(0)),
        "due_soon": sum((p["outstanding"] for p in pending if 0 <= p["days_until_due"] <= 7), Decimal(0)),
    }


def business_insights(db: Session, org_id: int, today: date):
    # Use the same active postings as the dashboard. Balance corrections,
    # voided settlements and future dates are excluded throughout.
    transactions = [t for t in get_transactions(db, org_id) if t.transaction_date <= today]
    monthly = defaultdict(_totals)
    expenses = []
    for t in transactions:
        _add(monthly[t.transaction_date.isoformat()[:7]], t)
        if t.transaction_type == "outflow":
            expenses.append({"id": t.id, "date": t.transaction_date,
                             "category": t.category, "amount": t.amount})
    spending = spending_analytics(expenses)
    categories = defaultdict(list)
    for row in spending["monthly"]:
        categories[row["month"]].append({"name": row["category"], "amount": row["amount"]})
    return {
        "as_of": today,
        "periods": {days: _period(transactions, today, days, width)
                    for days, width in ((7, 1), (30, 5), (90, 10))},
        "monthly": [{"month": m, **monthly[m], "categories": categories[m]} for m in sorted(monthly, reverse=True)],
        "unusual": sorted(spending["anomalies"], key=lambda a: a["date"], reverse=True),
        "receipts": _receivables(get_expected_payments(db, org_id), today),
    }
