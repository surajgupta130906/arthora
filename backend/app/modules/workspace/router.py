"""Authenticated, organization-scoped financial records."""
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict, model_validator
from sqlalchemy import select, inspect
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core.dates import business_today
from app.modules.accounting.router import router as accounting_router
from app.modules.budgets.variance import monthly_variance
from app.modules.intelligence.models import RiskModel, RiskPrediction  # Register workspace tables.
from app.database.session import get_db
from app.modules.workspace.categories import router as categories_router
from app.modules.workspace.settlements import Posting, apply_record
from app.modules.auth.dependencies import workspace_member, writable_workspace
from app.modules.organizations.models import Membership
from app.modules.finance.models import ADJUSTMENT_PREFIX, FinancialAccount, Transaction, ExpectedPayment
from app.modules.budgets.models import BudgetItem, BillSeries
from . import operations, series
from .bill_duplicates import check_bills, identity, lock_bills
from .history import snapshot, log
from app.modules.finance.service import account_positions, active_transactions, get_account_balances, locked_balance
from app.modules.forecasting.schemas import MultipleDelayScenarioRequest

router = APIRouter(prefix="/api/v1/workspaces/{org_id}", tags=["Workspace records"])
router.include_router(categories_router)
router.include_router(operations.router)
router.include_router(series.router)
router.include_router(accounting_router)


class Record(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", allow_inf_nan=False)


class AccountInput(Record):
    name: str = Field(min_length=1, max_length=100)
    account_type: Literal["bank", "cash", "other"]
    opening_balance: Decimal = Field(max_digits=19, decimal_places=4)
    opening_date: date
    is_active: bool = True


class TransactionInput(Record):
    account_id: int = Field(gt=0)
    transaction_type: Literal["inflow", "outflow"]
    category: str = Field(min_length=1, max_length=100)
    amount: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    description: str | None = Field(default=None, max_length=500)
    transaction_date: date

    @model_validator(mode="after")
    def check_actual_date(self):
        if self.transaction_date > business_today():
            raise ValueError("An actual transaction cannot be dated in the future")
        return self


class ScheduledInput(Record):
    posting: Posting | None = None
    already_recorded: bool = False


class PaymentInput(ScheduledInput):
    source_name: str = Field(min_length=1, max_length=150)
    source_type: str = Field(min_length=1, max_length=50)
    amount: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    due_date: date
    expected_date: date
    status: Literal["pending", "received", "cancelled"] = "pending"
    issued_date: date | None = None
    received_date: date | None = None
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def check_dates(self):
        if self.issued_date and self.issued_date > self.due_date:
            raise ValueError("Issue date must not follow due date")
        if self.received_date and (self.status != "received" or
                (self.issued_date and self.received_date < self.issued_date)):
            raise ValueError("Invalid received date")
        if self.status == "received" and not self.received_date:
            raise ValueError("Received payments require a received date")
        if self.received_date and self.received_date > business_today():
            raise ValueError("A received payment cannot have a future receipt date")
        if self.issued_date and self.expected_date < self.issued_date:
            raise ValueError("Expected date must not precede the issue date")
        return self


class BudgetInput(ScheduledInput):
    months: int = Field(default=1, ge=1, le=12)
    name: str = Field(min_length=1, max_length=150)
    category: str = Field(min_length=1, max_length=100)
    planned_amount: Decimal = Field(gt=0, max_digits=19, decimal_places=4)
    due_date: date
    priority: Literal["critical", "high", "normal", "optional"] = "normal"
    is_recurring: bool = False
    status: Literal["planned", "paid", "cancelled"] = "planned"


def serialize(record):
    data = {col.key: getattr(record, col.key) for col in inspect(type(record)).column_attrs
            if col.key != "posting_key"}
    if isinstance(record, Transaction):
        data["is_adjustment"] = record.is_adjustment
    if isinstance(record, BudgetItem) and record.status == "cancelled" and record.settled_amount > 0:
        data["status"] = "voided"
    if isinstance(record, (BudgetItem, ExpectedPayment)):
        data["remaining_amount"] = record.remaining_amount
    return data


def install_records(path: str, model, schema):
    def find(db, org_id, record_id):
        record = db.scalar(select(model).where(model.organization_id == org_id, model.id == record_id).with_for_update())
        if record is None:
            raise HTTPException(404, "Record not found")
        return record

    def validate(db, org_id, payload):
        if isinstance(payload, TransactionInput):
            account = db.scalar(select(FinancialAccount).where(
                FinancialAccount.id == payload.account_id, FinancialAccount.organization_id == org_id).with_for_update())
            if account is None:
                raise HTTPException(404, "Account not found")
            if not account.is_active:
                raise HTTPException(422, "Select an active account")
            if payload.transaction_date < account.opening_date:
                raise HTTPException(422, "Transaction predates account opening")

    def save(db, record, payload, creating, member):
        before = None if creating else snapshot(record)
        previous = identity(record) if model is BudgetItem and not creating else None
        try:
            with db.no_autoflush:
                validate(db, record.organization_id, payload)
                apply_record(db, record, payload, creating)
            if model is BudgetItem and (creating or previous != identity(record) or
                                        (before and before["status"] == "cancelled")):
                siblings = [r for r in db.new if isinstance(r, BudgetItem) and r is not record]
                check_bills(db, record.organization_id, [record, *siblings])
            if model is BudgetItem and not creating and record.series_id and not payload.posting:
                series_row = db.scalar(select(BillSeries).where(BillSeries.id == record.series_id,
                    BillSeries.organization_id == record.organization_id).with_for_update())
                series_row.version += 1
            db.flush()
            detail = {"before": before, "after": snapshot(record)}
            if getattr(payload, "posting", None):
                entry = db.scalar(select(Transaction).where(Transaction.organization_id == record.organization_id,
                    Transaction.posting_key == str(payload.posting.key)))
                detail["transaction"] = snapshot(entry)
            log(db, member, ("Created " if creating else "Updated ") + path, detail)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Duplicate payment or conflicting record. Refresh before retrying.")
        except HTTPException:
            db.rollback()
            raise
        result = serialize(record)
        if model is FinancialAccount:
            result["balance"] = get_account_balances(db, record.organization_id)[record.id]
        return result

    def list_records(org_id: int, member: Membership = Depends(workspace_member),
                     db: Session = Depends(get_db)):
        if model is FinancialAccount:
            return [{**serialize(account), "balance": balance, "balance_exact": format(balance, "f")}
                    for account, balance in account_positions(db, org_id)]
        query = (active_transactions(org_id, include_adjustments=True) if model is Transaction else
                 select(model).where(model.organization_id == org_id))
        records = db.scalars(query.order_by(model.id)).all()
        if model is BudgetItem:
            schedules = {row.id: {"version": row.version, "rolling": row.rolling,
                "next_month": row.next_month, **row.template}
                for row in db.scalars(select(BillSeries).where(BillSeries.organization_id == org_id))}
            return [{**serialize(row), **{"series_" + k: v for k, v in schedules.get(row.series_id, {}).items()}}
                    for row in records]
        return [serialize(record) for record in records]

    def create_record(org_id: int, payload: schema, member: Membership = Depends(writable_workspace),
                      db: Session = Depends(get_db)):
        if model is BudgetItem:
            lock_bills(db, org_id)
        record = model(organization_id=org_id)
        db.add(record)
        return save(db, record, payload, True, member)

    def update_record(org_id: int, record_id: int, payload: schema,
                      member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
        if model is BudgetItem:
            lock_bills(db, org_id)
        record = find(db, org_id, record_id)
        return save(db, record, payload, False, member)

    def delete_record(org_id: int, record_id: int, member: Membership = Depends(writable_workspace),
                      db: Session = Depends(get_db)):
        record = find(db, org_id, record_id)
        if getattr(record, "posting_key", None) or getattr(record, "settled_amount", None):
            raise HTTPException(409, "Linked payments cannot be deleted independently.")
        try:
            if model is BudgetItem and record.series_id:
                schedule = db.scalar(select(BillSeries).where(BillSeries.id == record.series_id,
                    BillSeries.organization_id == org_id).with_for_update())
                others = db.scalar(select(BudgetItem.id).where(BudgetItem.organization_id == org_id,
                    BudgetItem.series_id == record.series_id, BudgetItem.id != record.id).limit(1).with_for_update())
                schedule.version += 1
                if not others and schedule.rolling:
                    raise HTTPException(409, "Turn off automatic extension before deleting the last bill.")
            log(db, member, "Deleted " + path, {"before": snapshot(record)})
            db.delete(record)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This record is still in use.")

    router.add_api_route(f"/{path}", list_records, methods=["GET"], name=f"list_{path}")
    router.add_api_route(f"/{path}", create_record, methods=["POST"], status_code=201, name=f"create_{path}")
    router.add_api_route(f"/{path}/{{record_id}}", update_record, methods=["PUT"], name=f"update_{path}")
    router.add_api_route(f"/{path}/{{record_id}}", delete_record, methods=["DELETE"], status_code=204,
                         name=f"delete_{path}")


install_records("accounts", FinancialAccount, AccountInput)
install_records("transactions", Transaction, TransactionInput)
install_records("expected-payments", ExpectedPayment, PaymentInput)
install_records("budgets", BudgetItem, BudgetInput)


class BalanceAdjustment(Record):
    key: UUID
    mode: Literal["set", "add", "subtract"]
    amount: Decimal = Field(max_digits=19, decimal_places=4)
    expected_balance: Decimal = Field(max_digits=28, decimal_places=4)
    reason: str = Field(default="", max_length=300)


@router.post("/accounts/{record_id}/adjustments", status_code=201)
def adjust_balance(org_id: int, record_id: int, payload: BalanceAdjustment,
                   member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    account = db.scalar(select(FinancialAccount).where(
        FinancialAccount.organization_id == org_id, FinancialAccount.id == record_id
    ).with_for_update())
    if not account:
        raise HTTPException(404, "Account not found")
    today = business_today()
    if not account.is_active or account.opening_date > today:
        raise HTTPException(422, "Choose an active account that is already open.")
    before = locked_balance(db, account, today)
    if before != payload.expected_balance:
        raise HTTPException(409, "The balance changed. Check the latest amount before adjusting it.")
    if payload.mode == "set":
        change = payload.amount - before
    else:
        if payload.amount <= 0:
            raise HTTPException(422, "Enter a positive amount to add or subtract.")
        change = payload.amount if payload.mode == "add" else -payload.amount
    if not change:
        raise HTTPException(422, "The balance is already at this amount.")
    if abs(change) >= Decimal("1000000000000000"):
        raise HTTPException(422, "The change exceeds the maximum posting amount.")
    after = before + change
    note = f"₹{before:f} → ₹{after:f}"
    if payload.reason:
        note += " · " + payload.reason
    entry = Transaction(
        organization_id=org_id, account_id=record_id, transaction_date=today,
        transaction_type="inflow" if change > 0 else "outflow", amount=abs(change),
        category="Balance adjustment", description=note,
        posting_key=ADJUSTMENT_PREFIX + payload.key.hex,
    )
    db.add(entry)
    try:
        db.flush()
        log(db, member, "Adjusted balance", {"transaction": snapshot(entry), "before": before, "after": after})
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Adjustment already recorded or conflicting. Check the latest balance.") from exc
    return {"account_id": record_id, "previous_balance": before, "change": change,
            "balance": after, "transaction_id": entry.id}


class VoidBill(Record):
    confirmed_amount: Decimal = Field(gt=0, max_digits=19, decimal_places=4)


@router.post("/budgets/{record_id}/void")
def void_bill(org_id: int, record_id: int, payload: VoidBill,
              member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    # Lock in the same order as a payment. Never infer links from dates or amounts.
    bill = db.scalar(select(BudgetItem).where(
        BudgetItem.organization_id == org_id, BudgetItem.id == record_id
    ).with_for_update())
    if bill is None:
        raise HTTPException(404, "Bill not found")
    if bill.status == "cancelled" or bill.settled_amount != payload.confirmed_amount:
        raise HTTPException(409, "This bill has changed or has no linked payments. Refresh and check again.")
    entries = db.scalars(select(Transaction).where(
        Transaction.organization_id == org_id, Transaction.budget_id == record_id, Transaction.reversed.is_(False)
    ).with_for_update()).all()
    if (not entries or sum(t.amount for t in entries) != bill.settled_amount
            or any(t.transaction_type != "outflow" or not t.posting_key or t.payment_id for t in entries)):
        raise HTTPException(409, "Linked payments do not match this bill. No changes made.")

    # Keep settled_amount and the original posting keys so the record stays locked
    # and a retried payment cannot re-create the expense.
    log(db, member, "Voided bill", {"bill": snapshot(bill), "transactions": [snapshot(t) for t in entries]})
    bill.status = "cancelled"
    db.commit()
    return serialize(bill)


@router.get("/summary")
def summary(org_id: int, member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    """Read related cards and the timeline in the same database transaction."""
    from app.modules.finance.service import get_dashboard
    from app.modules.forecasting.router import run_forecast
    return {"dashboard": get_dashboard(db, org_id), "forecast": run_forecast(db, org_id)}


@router.get("/insights")
def insights(org_id: int, member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    from app.modules.intelligence.insights import business_insights
    return business_insights(db, org_id, business_today())


@router.get("/budget-variance")
def budget_variance(org_id: int, month: str | None = None,
                    member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    return monthly_variance(db, org_id, month)


@router.get("/dashboard")
def dashboard(org_id: int, member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    from app.modules.finance.service import get_dashboard
    return get_dashboard(db, org_id)


@router.get("/forecast")
def forecast(org_id: int, member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    from app.modules.forecasting.router import run_forecast
    return run_forecast(db, org_id)


@router.post("/simulate-delays")
def simulate_delays(org_id: int, request: MultipleDelayScenarioRequest, member: Membership = Depends(workspace_member),
    db: Session = Depends(get_db)):
    from app.modules.forecasting.router import run_multiple_delay_scenario
    return run_multiple_delay_scenario(db, org_id, request)


@router.get("/analytics")
def analytics(org_id: int, member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    from app.modules.intelligence.workspace import workspace_analytics
    return workspace_analytics(db, org_id)


def _risk_report(db, org_id, *, save):
    try:
        from app.modules.intelligence.workspace import workspace_risk
    except ImportError as exc:
        raise HTTPException(503, "Risk analysis dependencies are missing. Check the backend environment.",
                            headers={"X-Risk-Error": "dependencies"}) from exc

    today = business_today()
    inspector = inspect(db.connection())
    if not all(inspector.has_table(model.__tablename__) for model in (RiskModel, RiskPrediction)):
        # This path is read-only even on POST. Never change schema or invent tracking data.
        return {**workspace_risk(db, org_id, today, preview_only=True),
                "tracking_unavailable": "migration_required"}

    try:
        return workspace_risk(db, org_id, today, save=save)
    except IntegrityError:
        # Simultaneous runs share the same history and first-prediction keys.
        db.rollback()
        if not save:
            raise
        return workspace_risk(db, org_id, today, save=True)
    except DBAPIError as exc:
        db.rollback()
        if exc.orig.args and exc.orig.args[0] in (1142, 1143):
            raise HTTPException(503, "Database permissions prevent risk analysis.",
                                headers={"X-Risk-Error": "permissions"}) from exc
        raise


@router.get("/risk-intelligence")
def risk_intelligence(org_id: int, member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    return _risk_report(db, org_id, save=False)


@router.post("/risk-intelligence")
def track_risk(org_id: int, member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    return _risk_report(db, org_id, save=True)


class CsvImport(Record):
    csv_text: str = Field(min_length=1, max_length=1_000_000)


@router.post("/transactions/import")
def import_transactions(org_id: int, payload: CsvImport,
                        member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    import csv
    import io
    from pydantic import ValidationError

    reader = csv.DictReader(io.StringIO(payload.csv_text.lstrip("\ufeff")))
    required = {"account_id", "transaction_type", "category", "amount", "transaction_date"}
    allowed = required | {"description"}
    if not reader.fieldnames or not required <= set(reader.fieldnames) or not set(reader.fieldnames) <= allowed:
        raise HTTPException(422, "Invalid CSV columns")
    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise HTTPException(422, "Duplicate CSV columns")
    accounts = {a.id: a for a in db.scalars(select(FinancialAccount).where(
        FinancialAccount.organization_id == org_id)).all()}
    def key(item):
        return (item.account_id, item.transaction_type, item.category, item.amount,
                item.transaction_date, item.description or "")
    existing = {key(t) for t in db.scalars(active_transactions(org_id))}
    rows = []
    try:
        for line, row in enumerate(reader, start=2):
            if line > 1001:
                raise HTTPException(422, "CSV exceeds 1000 rows")
            try:
                item = TransactionInput.model_validate(row)
            except ValidationError:
                raise HTTPException(422, f"Invalid transaction at CSV row {line}")
            account = accounts.get(item.account_id)
            if not account or not account.is_active or item.transaction_date < account.opening_date:
                raise HTTPException(422, f"Invalid account or date at CSV row {line}")
            if key(item) in existing:
                raise HTTPException(409, f"Duplicate transaction at CSV row {line}")
            existing.add(key(item))
            rows.append(item)
    except csv.Error:
        raise HTTPException(422, "Malformed CSV")
    if not rows:
        raise HTTPException(422, "CSV contains no transactions")
    imported = [Transaction(organization_id=org_id, **item.model_dump()) for item in rows]
    db.add_all(imported)
    try:
        db.flush()
        log(db, member, "Imported transactions", {"transaction_ids": [row.id for row in imported]})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Import conflicts with existing data")
    return {"imported": len(rows)}
