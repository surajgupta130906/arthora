"""Monthly schedules use a stored anchor and cursor independent of paid or deleted rows."""
from calendar import monthrange
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dates import business_today
from app.database.session import get_db
from app.modules.auth.dependencies import writable_workspace
from app.modules.budgets.models import BillSeries, BudgetItem
from app.modules.organizations.models import Membership
from .history import log, commit, snapshot
from .bill_duplicates import lock_bills, identity, check_bills, duplicates

router = APIRouter()


def month_start(d, offset=0):
    year, month = divmod(d.year * 12 + d.month - 1 + offset, 12)
    if year > 9999:
        raise HTTPException(422, "Monthly schedule exceeds the calendar.")
    return date(year, month + 1, 1)


def occurrence(template, month):
    day = min(template["day"], monthrange(month.year, month.month)[1])
    return {"due_date": month.replace(day=day), "name": template["name"],
            "category": template["category"], "priority": template["priority"],
            "planned_amount": Decimal(template["amount"])}


def extend(db, series, count):
    for _ in range(count):
        m = series.next_month
        db.add(BudgetItem(organization_id=series.organization_id, series_id=series.id, series_month=m,
            is_recurring=True, status="planned", **occurrence(series.template, m)))
        series.next_month = month_start(m, 1)


def start(db, rows, count=0, rolling=False):
    last = rows[-1]
    template = dict(day=max(r.due_date.day for r in rows), name=last.name, category=last.category,
                    amount=str(last.planned_amount), priority=last.priority)
    series = BillSeries(id=str(uuid4()), organization_id=last.organization_id, template=template,
                        next_month=month_start(last.due_date, 1), rolling=rolling)
    db.add(series)
    db.flush()
    for item in rows:
        item.series_id, item.series_month = series.id, month_start(item.due_date)
    extend(db, series, count)
    return series


class Group(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=120)


@router.post("/series/group")
def group(org_id: int, payload: Group, member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    rows = db.scalars(select(BudgetItem).where(BudgetItem.organization_id == org_id, BudgetItem.id.in_(payload.ids))
                      .order_by(BudgetItem.due_date).with_for_update()).all()
    if len(rows) != len(payload.ids) or any(r.series_id or not r.is_recurring or r.status != "planned"
                                            or r.settled_amount for r in rows):
        raise HTTPException(409, "Select only ungrouped, unpaid monthly bills in this workspace.")
    if len({month_start(r.due_date) for r in rows}) != len(rows):
        raise HTTPException(422, "Select at most one bill per month.")
    series = start(db, rows)
    log(db, member, "Grouped monthly bills", {"series": series.id, "bill_ids": payload.ids})
    commit(db)
    return {"series_id": series.id}


class EditSeries(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    version: int = Field(gt=0)
    scope: Literal["all", "following", "new"]
    name: str = Field(min_length=1, max_length=150)
    category: str = Field(min_length=1, max_length=100)
    priority: Literal["critical", "high", "normal", "optional"]
    amount: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    day: int = Field(ge=1, le=31)
    append_months: int = Field(ge=0, le=12)
    rolling: bool


def roll(db, series):
    # Keep this month plus the next eleven months on file, only after opt-in.
    today = business_today()
    # Opting into rolling from an old template must never invent past obligations.
    series.next_month = max(series.next_month, month_start(today))
    target = month_start(today, 12)
    count = max(0, (target.year-series.next_month.year)*12 + target.month-series.next_month.month)
    extend(db, series, count)
    return count


@router.put("/budgets/{record_id}/series")
def edit(org_id: int, record_id: int, payload: EditSeries,
         member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    lock_bills(db, org_id)
    series = db.scalar(select(BillSeries).join(BudgetItem, BudgetItem.series_id == BillSeries.id).where(
        BudgetItem.id == record_id, BudgetItem.organization_id == org_id,
        BillSeries.organization_id == org_id).with_for_update())
    if not series:
        raise HTTPException(404, "Monthly series not found.")
    if payload.version != series.version:
        raise HTTPException(409, "Schedule changed. Refresh before editing.")
    rows = db.scalars(select(BudgetItem).where(BudgetItem.series_id == series.id,
        BudgetItem.organization_id == org_id).order_by(BudgetItem.series_month).with_for_update()).all()
    first = next(r.series_month for r in rows if r.id == record_id)
    before = snapshot(series)
    series.template = payload.model_dump(mode="json", include={"name","priority","category","amount","day"})
    series.rolling = payload.rolling
    series.version += 1
    updated, changed = [], []
    for row in rows:
        if payload.scope == "new" or (payload.scope == "following" and row.series_month < first):
            continue
        if row.status != "planned" or row.settled_amount or not row.is_recurring:
            continue
        previous = identity(row)
        updated.append(snapshot(row))
        for field, value in occurrence(series.template, row.series_month).items():
            setattr(row, field, value)
        if previous != identity(row):
            changed.append(row)
    extend(db, series, payload.append_months)
    added = payload.append_months + (roll(db, series) if series.rolling else 0)
    check_bills(db, org_id, changed + [b for b in db.new if isinstance(b, BudgetItem)])
    log(db, member, "Changed monthly schedule", {"before": before, "after": snapshot(series),
        "previous_bills": updated, "added": added})
    commit(db)
    return {"updated": len(updated), "added": added}


@router.post("/series/roll")
def roll_due(org_id: int, member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    lock_bills(db, org_id)
    due = db.scalars(select(BillSeries).where(BillSeries.organization_id == org_id,
        BillSeries.rolling.is_(True), BillSeries.next_month < month_start(business_today(), 12))
        .order_by(BillSeries.id).with_for_update()).all()
    counts = {series.id: roll(db, series) for series in due}
    skipped = {series.id: [] for series in due}
    # An older overlapping schedule must not prevent other renewals or alerts.
    generated = [row for row in db.new if isinstance(row, BudgetItem)]
    for row, _ in duplicates(db, org_id, generated):
        skipped[row.series_id].append(row.due_date)
        counts[row.series_id] -= 1
        db.expunge(row)
    for series in due:
        series.version += 1
        log(db, member, "Extended monthly schedule", {"series": series.id,
            "added": counts[series.id], "skipped_duplicate_dates": skipped[series.id]})
    commit(db)
    return {"added": sum(counts.values())}
