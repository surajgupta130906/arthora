"""Prevent repeat bill entry while preserving existing ledger and schedule history."""
from unicodedata import normalize

from fastapi import HTTPException
from sqlalchemy import select

from app.modules.budgets.models import BudgetItem
from app.modules.organizations.models import Organization


def label(value):
    return " ".join(normalize("NFKC", value).casefold().split())


def identity(bill):
    return (label(bill.name), label(bill.category), bill.due_date, bill.planned_amount)


def lock_bills(db, org_id):
    # Even the first bill on a date needs a common lock for simultaneous saves.
    db.scalar(select(Organization.id).where(Organization.id == org_id).with_for_update())


def duplicates(db, org_id, changed):
    """Check the whole proposed batch atomically, including generated months."""
    rows = [b for b in changed if b.status != "cancelled"]
    if not rows:
        return
    changed_ids = {b.id for b in rows if b.id is not None}
    with db.no_autoflush:
        existing = db.scalars(select(BudgetItem).where(
            BudgetItem.organization_id == org_id, BudgetItem.status != "cancelled",
            BudgetItem.due_date.in_({b.due_date for b in rows})
        ).with_for_update()).all()

    def key(b):
        # Historical imports and posted payments have different cash semantics.
        return identity(b), b.status, b.status == "paid" and bool(b.settled_amount)

    seen = {key(b): b for b in existing if b.id not in changed_ids}
    for b in rows:
        other = seen.get(key(b))
        if other is not None:
            yield b, other
        else:
            seen[key(b)] = b


def check_bills(db, org_id, changed):
    for bill, other in duplicates(db, org_id, changed):
        ref = f"bill #{other.id}" if other.id else "another scheduled bill"
        raise HTTPException(409, f"{bill.name} duplicates {ref} due {bill.due_date}. "
                            "Use the existing bill or add a distinct invoice reference to its name.")
