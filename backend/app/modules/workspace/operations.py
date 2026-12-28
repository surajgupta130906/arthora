"""Workspace audit, individual settlement reversals, reconciliation and decisions."""
from decimal import Decimal
from hashlib import sha256
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dates import business_today
from app.database.session import get_db
from app.modules.auth.dependencies import writable_workspace, workspace_member
from app.modules.auth.models import User
from app.modules.budgets.models import BudgetItem, WorkspaceEvent
from app.modules.budgets.variance import monthly_variance
from app.modules.finance.models import ExpectedPayment, Transaction
from app.modules.forecasting.router import run_forecast, run_multiple_delay_scenario
from app.modules.forecasting.schemas import MultipleDelayScenarioRequest
from app.modules.organizations.models import Membership
from .history import log, commit, snapshot
from .matching import candidates, check_transaction, match_preview

router = APIRouter()


class Correction(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", allow_inf_nan=False)
    reason: str = Field(min_length=1, max_length=300)
    confirmed_amount: Decimal = Field(gt=0, max_digits=19, decimal_places=4)


def locked(db, model, org_id, record_id):
    row = db.scalar(select(model).where(model.organization_id == org_id,
                    model.id == record_id).with_for_update().execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(404, "Record not found")
    return row


@router.post("/transactions/{record_id}/reverse")
def reverse(org_id: int, record_id: int, payload: Correction,
            member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    ids = db.execute(select(Transaction.budget_id, Transaction.payment_id).where(
        Transaction.id == record_id, Transaction.organization_id == org_id)).first()
    if not ids or not (ids.budget_id or ids.payment_id):
        raise HTTPException(409, "Select a linked payment or receipt.")
    receipt = bool(ids.payment_id)
    parent = locked(db, ExpectedPayment if receipt else BudgetItem, org_id, ids.payment_id or ids.budget_id)
    link = Transaction.payment_id if receipt else Transaction.budget_id
    rows = db.scalars(select(Transaction).where(Transaction.organization_id == org_id,
        link == parent.id, Transaction.reversed.is_(False)).with_for_update()).all()
    tx = next((row for row in rows if row.id == record_id), None)
    if (not tx or tx.amount != payload.confirmed_amount or parent.status == "cancelled"
            or sum(t.amount for t in rows) != parent.settled_amount):
        raise HTTPException(409, "The payment changed or was already reversed. Refresh and check again.")
    before = snapshot(parent)
    tx.reversed = True
    parent.settled_amount -= tx.amount
    if receipt:
        parent.status = "pending"
        parent.received_date = None
    else:
        # Reversing an earlier instalment can leave a monthly budget fully covered.
        parent.status = "paid" if parent.settled_amount >= parent.planned_amount else "planned"
    log(db, member, "Reversed receipt" if receipt else "Reversed payment",
        {"reason": payload.reason, "transaction": snapshot(tx), "before": before, "after": snapshot(parent)})
    commit(db)
    return {"remaining_amount": parent.remaining_amount}


class Match(Correction):
    kind: Literal["budgets", "expected-payments"]
    source_id: int = Field(gt=0)
    reason: str = Field(default="", max_length=300)
    snapshot: str | None = Field(default=None, min_length=64, max_length=64)


@router.get("/transactions/{record_id}/matches")
def list_matches(org_id: int, record_id: int, member: Membership = Depends(writable_workspace),
                 db: Session = Depends(get_db)):
    tx = db.scalar(select(Transaction).where(Transaction.organization_id == org_id,
                                             Transaction.id == record_id))
    if not tx:
        raise HTTPException(404, "Transaction not found.")
    return candidates(db, org_id, tx)


@router.post("/transactions/{record_id}/match")
def match(org_id: int, record_id: int, payload: Match,
          member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    receipt = payload.kind == "expected-payments"
    parent = locked(db, ExpectedPayment if receipt else BudgetItem, org_id, payload.source_id)
    tx = locked(db, Transaction, org_id, record_id)
    check_transaction(tx)
    link = Transaction.payment_id if receipt else Transaction.budget_id
    latest = db.scalar(select(Transaction.transaction_date).where(
        Transaction.organization_id == org_id, link == parent.id, Transaction.reversed.is_(False)
    ).order_by(Transaction.transaction_date.desc()).limit(1).with_for_update())
    preview = match_preview(tx, parent, latest)
    # Previous clients could only confirm exact, already-completed records.
    if (not preview or tx.amount != payload.confirmed_amount
            or (payload.snapshot is None and not preview["historical"])
            or (payload.snapshot is not None and preview["snapshot"] != payload.snapshot)):
        raise HTTPException(409, "These records no longer match. Refresh the list and review the amount and dates.")

    before, source_before = snapshot(tx), snapshot(parent)
    tx.posting_key = str(uuid4())
    parent.settled_amount += tx.amount
    if receipt:
        tx.payment_id = parent.id
        if not preview["partial"]:
            parent.status = "received"
            parent.received_date = tx.transaction_date
    else:
        tx.budget_id = parent.id
        if not preview["partial"]:
            parent.status = "paid"
    log(db, member, "Matched historical transaction" if preview["historical"] else "Matched transaction",
        {"reason": payload.reason, "before": before, "after": snapshot(tx),
         "source_before": source_before, "source": snapshot(parent)})
    commit(db)
    return {"matched": tx.id, "name": preview["name"], "remaining": preview["remaining"],
            "status": parent.status, "over_budget": preview["over_budget"]}


@router.get("/activity")
def activity(org_id: int, approvals: bool = False, before: int | None = Query(None, gt=0),
             member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    stmt = select(WorkspaceEvent, User.full_name).join(User, User.id == WorkspaceEvent.user_id).where(
        WorkspaceEvent.organization_id == org_id, WorkspaceEvent.action != "Read alert")
    if approvals:
        stmt = stmt.where(WorkspaceEvent.action == "Approved plan")
    if before:
        stmt = stmt.where(WorkspaceEvent.id < before)
    rows = db.execute(stmt.order_by(WorkspaceEvent.id.desc()).limit(26)).all()
    return {"items": [{"id": e.id, "who": name, "when": e.created_at.isoformat() + "Z",
             "action": e.action, "detail": e.detail} for e, name in rows[:25]],
            "before": rows[24][0].id if len(rows) > 25 else None}


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request: MultipleDelayScenarioRequest
    snapshot: str = Field(min_length=64, max_length=64)
    choice: Literal["combined", "collect", "optional", "negotiate"]
    note: str = Field(default="", max_length=300)


@router.post("/approvals", status_code=201)
def approve(org_id: int, payload: Approval, member: Membership = Depends(writable_workspace),
            db: Session = Depends(get_db)):
    result = run_multiple_delay_scenario(db, org_id, payload.request)
    plan = result["planning"]
    if plan["snapshot"] != payload.snapshot:
        raise HTTPException(409, "The schedule changed. Compare again before approving.")
    option = plan["combined"] if payload.choice == "combined" else next(
        (o for o in plan["options"] if o["kind"] == payload.choice), None)
    if not option:
        raise HTTPException(422, "This alternative is unavailable.")
    log(db, member, "Approved plan", {"choice": payload.choice, "note": payload.note,
        "scenario": plan["request"], "delays": result["delayed_payments"],
        "original_gap": result["scenario"]["maximum_funding_gap"], "plan": option},
        "plan-" + payload.snapshot + "-" + payload.choice)
    commit(db)
    return {"approved": True}


def notifications(db, org_id):
    today = business_today()
    report = monthly_variance(db, org_id)
    alerts = []

    def add(key, section, text, amount):
        fingerprint = sha256(f"{key}|{amount:.4f}".encode()).hexdigest()
        alerts.append({"id": fingerprint, "section": section, "text": text, "amount": amount})

    for row in report["categories"]:
        if row["variance"] < 0:
            add(f"{report['month']}:{row['category'].casefold()}", "budgets",
                row["category"] + (" over budget" if row["budget"] else " unbudgeted spending"), -row["variance"])
    for p in db.scalars(select(ExpectedPayment).where(ExpectedPayment.organization_id == org_id,
            ExpectedPayment.status == "pending", ExpectedPayment.due_date < today).order_by(ExpectedPayment.due_date)):
        add(f"receipt:{p.id}:{p.due_date}", "expected-payments",
            f"{p.source_name} overdue since {p.due_date}", p.remaining_amount)
    for b in db.scalars(select(BudgetItem).where(BudgetItem.organization_id == org_id,
            BudgetItem.status == "planned", BudgetItem.due_date < today).order_by(BudgetItem.due_date)):
        add(f"bill:{b.id}:{b.due_date}", "budgets", f"{b.name} overdue since {b.due_date}", b.remaining_amount)
    forecast = run_forecast(db, org_id)
    if forecast["maximum_funding_gap"]:
        day = forecast["first_shortage_date"] or today
        add(f"gap:{day}", "Forecast", f"Projected cash shortage from {day}", forecast["maximum_funding_gap"])
    return alerts


@router.get("/alerts")
def alerts(org_id: int, member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    items = notifications(db, org_id)
    read = set(db.scalars(select(WorkspaceEvent.dedup).where(WorkspaceEvent.organization_id == org_id,
        WorkspaceEvent.user_id == member.user_id, WorkspaceEvent.action == "Read alert",
        WorkspaceEvent.dedup.in_([a["id"] for a in items]))))
    return [{**a, "read": a["id"] in read} for a in items]


@router.post("/alerts/{alert_id}/read")
def mark_read(org_id: int, alert_id: str, member: Membership = Depends(workspace_member),
              db: Session = Depends(get_db)):
    if not any(a["id"] == alert_id for a in notifications(db, org_id)):
        raise HTTPException(404, "Alert has cleared.")
    if not db.scalar(select(WorkspaceEvent.id).where(WorkspaceEvent.organization_id == org_id,
            WorkspaceEvent.user_id == member.user_id, WorkspaceEvent.dedup == alert_id)):
        log(db, member, "Read alert", {}, alert_id)
        commit(db)
    return {"read": True}
