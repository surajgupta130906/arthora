from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.dates import business_today
from app.modules.finance.models import (
    FinancialAccount,
    Transaction,
    ExpectedPayment,
)
from app.modules.budgets.models import BudgetItem


ZERO = Decimal("0")


def active_transactions(org_id: int, *, include_adjustments: bool = False):
    """Reporting excludes corrections. Ledger and balances explicitly include them."""
    # Join the bill so locking reads also see its current void status.
    query = select(Transaction).outerjoin(BudgetItem, (
        (BudgetItem.id == Transaction.budget_id) & (BudgetItem.organization_id == org_id)
    )).where(
        Transaction.organization_id == org_id, Transaction.reversed.is_(False),
        (BudgetItem.id.is_(None) | (BudgetItem.status != "cancelled") | (BudgetItem.settled_amount == 0)),
    )
    return query if include_adjustments else query.where(~Transaction.is_adjustment)


def signed_amount():
    return case((Transaction.transaction_type == "inflow", Transaction.amount), else_=-Transaction.amount)


def locked_balance(db: Session, account: FinancialAccount, today: date) -> Decimal:
    # A normal SELECT may reuse the earlier authentication snapshot on MySQL.
    # Lock the current ledger rows after locking the selected account.
    amounts = active_transactions(account.organization_id, include_adjustments=True).where(
        Transaction.account_id == account.id,
        Transaction.transaction_date.between(account.opening_date, today),
    ).with_only_columns(signed_amount(), maintain_column_froms=True).with_for_update()
    return account.opening_balance + sum(db.scalars(amounts), ZERO)


def get_transactions(db: Session, org_id: int):
    return db.scalars(active_transactions(org_id).order_by(
        Transaction.transaction_date.desc(), Transaction.id.desc()
    )).all()


def get_expected_payments(db: Session, org_id: int):

    return db.scalars(
        select(ExpectedPayment)
        .where(ExpectedPayment.organization_id == org_id)
        .order_by(ExpectedPayment.expected_date)
    ).all()


def get_budget_items(db: Session, org_id: int):

    return db.scalars(
        select(BudgetItem)
        .where(BudgetItem.organization_id == org_id)
        .order_by(BudgetItem.due_date)
    ).all()


def account_positions(db: Session, org_id: int):
    """One current balance per account, with the original opening amount intact."""
    today = business_today()
    # Aggregate once for the entire workspace. Keep the cutoff independent
    # of the dashboard's rolling 30-day expense window.
    movements = (
        active_transactions(org_id, include_adjustments=True)
        .with_only_columns(Transaction.account_id, func.sum(signed_amount()).label("net"))
        .join(FinancialAccount, FinancialAccount.id == Transaction.account_id)
        .where(FinancialAccount.organization_id == org_id,
               Transaction.transaction_date.between(FinancialAccount.opening_date, today))
        .group_by(Transaction.account_id)
        .subquery()
    )
    rows = db.execute(
        select(FinancialAccount, movements.c.net)
        .outerjoin(movements, movements.c.account_id == FinancialAccount.id)
        .where(FinancialAccount.organization_id == org_id)
        .order_by(FinancialAccount.id)
    )
    return [(account, account.opening_balance + (net or ZERO) if account.opening_date <= today else ZERO)
            for account, net in rows]


def get_account_balances(db: Session, org_id: int):
    return {account.id: balance for account, balance in account_positions(db, org_id)}


def get_dashboard(db: Session, org_id: int):

    today = business_today()
    period_start = today - timedelta(days=29)

    positions = account_positions(db, org_id)
    transactions = get_transactions(db, org_id)
    payments = get_expected_payments(db, org_id)
    budgets = get_budget_items(db, org_id)

    available_cash = sum((balance for _, balance in positions), ZERO)

    total_inflow = ZERO
    total_outflow = ZERO

    expense_categories = {}

    for transaction in transactions:

        if not (
            period_start
            <= transaction.transaction_date
            <= today
        ):
            continue

        if transaction.transaction_type == "inflow":

            total_inflow += transaction.amount

        else:

            total_outflow += transaction.amount

            category = transaction.category

            expense_categories[category] = (
                expense_categories.get(category, ZERO)
                + transaction.amount
            )

    expected_inflow = sum(
        (
            payment.remaining_amount
            for payment in payments
            if payment.status == "pending"
        ),
        ZERO
    )

    planned_expenses = sum(
        (
            item.remaining_amount
            for item in budgets
            if item.status == "planned"
        ),
        ZERO
    )

    return {
        "available_cash": available_cash,
        "total_inflow": total_inflow,
        "total_outflow": total_outflow,
        "net_cash_flow": total_inflow - total_outflow,
        "expected_inflow": expected_inflow,
        "planned_expenses": planned_expenses,
        "projected_balance": (
            available_cash
            + expected_inflow
            - planned_expenses
        ),
        "expense_categories": [
            {
                "name": name,
                "amount": amount
            }
            for name, amount in expense_categories.items()
        ],
        "accounts": [
            {
                "id": account.id,
                "name": account.name,
                "type": account.account_type,
                "opening_date": account.opening_date,
                "is_active": account.is_active,
                "balance": balance,
            }
            for account, balance in positions
        ],
        "transaction_count": len(transactions),
        "period_start": period_start,
        "period_end": today,
    }
