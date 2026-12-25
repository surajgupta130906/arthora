"""Workspace payments and ledger entries commit in one database transaction."""
from calendar import monthrange
from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dates import business_today
from app.modules.budgets.models import BudgetItem
from app.modules.finance.models import ExpectedPayment, FinancialAccount, Transaction


class Posting(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    key: UUID
    account_id: int = Field(gt=0)
    date_paid: date
    amount: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    prior_settled: Decimal = Field(ge=0, max_digits=19, decimal_places=4)


def apply_record(db: Session, record, payload, creating: bool):
    values = payload.model_dump(exclude={"posting", "already_recorded", "months"})
    if isinstance(record, Transaction) and record.posting_key:
        raise HTTPException(409, "Linked transactions cannot be changed independently.")
    if isinstance(record, FinancialAccount) and not creating and payload.opening_date > record.opening_date:
        earlier = db.scalar(select(Transaction.id).where(
            Transaction.account_id == record.id, Transaction.organization_id == record.organization_id,
            Transaction.transaction_date < payload.opening_date).limit(1).with_for_update())
        if earlier:
            raise HTTPException(409, "Opening date must precede or match the first transaction.")
    if isinstance(record, (ExpectedPayment, BudgetItem)):
        apply_schedule(db, record, payload, values, creating)
    else:
        for key, value in values.items():
            setattr(record, key, value)


def apply_schedule(db, record, payload, values, creating):
    receipt = isinstance(record, ExpectedPayment)
    final, pending = ("received", "pending") if receipt else ("paid", "planned")
    posting = payload.posting
    prior = record.settled_amount or Decimal(0)
    already_closed = not creating and record.status == final
    months = getattr(payload, "months", 1)
    if months > 1 and (not creating or not payload.is_recurring or payload.status != pending):
        raise HTTPException(422, "Only new planned recurring bills can start a monthly schedule.")
    if posting and (payload.status != final or payload.already_recorded):
        raise HTTPException(422, "Select paid or received to post a payment.")
    if payload.already_recorded and (not creating or payload.status != final):
        raise HTTPException(422, "Historical entries must be created as paid or received.")
    if prior and (not posting or already_closed):
        raise HTTPException(409, "Payment already posted. Refresh to see the current balance.")
    if already_closed and posting:
        raise HTTPException(409, "This historical entry was already marked complete.")
    if not creating and record.status == "cancelled" and posting:
        raise HTTPException(409, "Reopen the cancelled record before posting a payment.")
    if payload.status == final and not (posting or already_closed or payload.already_recorded):
        raise HTTPException(422, "Choose the payment account and date.")
    if prior:
        for key, value in values.items():
            if key not in {"status", "received_date"} and value != getattr(record, key):
                raise HTTPException(409, "Details cannot change after a partial payment.")
    for key, value in values.items():
        setattr(record, key, value)

    if months > 1:
        anchor = record.due_date
        for offset in range(1, months):
            year, month = divmod(anchor.year * 12 + anchor.month - 1 + offset, 12)
            if year > 9999:
                raise HTTPException(422, "Monthly schedule exceeds the supported date range.")
            due = date(year, month + 1, min(anchor.day, monthrange(year, month + 1)[1]))
            db.add(BudgetItem(organization_id=record.organization_id, **{**values, "due_date": due}))
    if not posting:
        return

    org = record.organization_id
    total = record.amount if receipt else record.planned_amount
    if posting.prior_settled != prior:
        raise HTTPException(409, "This balance changed. Refresh before posting again.")
    if posting.amount > total - prior:
        raise HTTPException(422, "Payment exceeds the outstanding balance.")
    account = db.scalar(select(FinancialAccount).where(
        FinancialAccount.organization_id == org, FinancialAccount.id == posting.account_id).with_for_update())
    if not account or not account.is_active:
        raise HTTPException(422, "Choose an active account in this workspace.")
    if not account.opening_date <= posting.date_paid <= business_today():
        raise HTTPException(422, "Payment must be between account opening and today.")
    if receipt and posting.date_paid != payload.received_date:
        raise HTTPException(422, "Receipt dates must agree.")
    if prior:
        link = Transaction.payment_id if receipt else Transaction.budget_id
        latest = db.scalar(select(Transaction.transaction_date).where(
            Transaction.organization_id == org, link == record.id
        ).order_by(Transaction.transaction_date.desc()).limit(1).with_for_update())
        if latest and posting.date_paid < latest:
            raise HTTPException(422, "Payment predates the previous instalment.")
    record.settled_amount = prior + posting.amount
    if record.settled_amount < total:
        record.status = pending
        if receipt:
            record.received_date = None
    db.flush()
    db.add(Transaction(
        organization_id=org, account_id=account.id, amount=posting.amount,
        transaction_type="inflow" if receipt else "outflow",
        category="Customer receipt" if receipt else record.category,
        description=record.source_name if receipt else record.name,
        transaction_date=posting.date_paid, posting_key=str(posting.key),
        payment_id=record.id if receipt else None, budget_id=None if receipt else record.id,
    ))
