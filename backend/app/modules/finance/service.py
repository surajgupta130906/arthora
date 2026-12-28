from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dates import business_today
from app.modules.finance.models import (
    FinancialAccount,
    Transaction,
    ExpectedPayment,
)
from app.modules.budgets.models import BudgetItem


ZERO = Decimal("0")


def get_accounts(db: Session, org_id: int):

    return db.scalars(
        select(FinancialAccount).where(
            FinancialAccount.organization_id == org_id
        )
    ).all()


def active_transactions(org_id: int):
    """Voiding a bill cancels its linked outflows, retaining the original rows."""
    voided = select(BudgetItem.id).where(
        BudgetItem.organization_id == org_id,
        BudgetItem.id == Transaction.budget_id,
        BudgetItem.status == "cancelled",
        BudgetItem.settled_amount > 0,
    ).exists()
    return select(Transaction).where(Transaction.organization_id == org_id, ~voided)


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


def get_account_balances(db: Session, org_id: int):

    today = business_today()

    accounts = get_accounts(db, org_id)
    transactions = get_transactions(db, org_id)

    balances = {
        account.id: account.opening_balance
        for account in accounts
        if account.opening_date <= today
    }

    opening_dates = {
        account.id: account.opening_date
        for account in accounts
    }

    for transaction in transactions:

        account_id = transaction.account_id

        if account_id not in balances:
            continue

        if not (
            opening_dates[account_id]
            <= transaction.transaction_date
            <= today
        ):
            continue

        if transaction.transaction_type == "inflow":

            balances[account_id] += transaction.amount

        else:

            balances[account_id] -= transaction.amount

    return balances


def get_dashboard(db: Session, org_id: int):

    today = business_today()
    period_start = today - timedelta(days=29)

    accounts = get_accounts(db, org_id)
    transactions = get_transactions(db, org_id)
    payments = get_expected_payments(db, org_id)
    budgets = get_budget_items(db, org_id)

    balances = get_account_balances(db, org_id)

    available_cash = sum(
        balances.values(),
        ZERO
    )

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
            payment.amount - payment.settled_amount
            for payment in payments
            if payment.status == "pending"
        ),
        ZERO
    )

    planned_expenses = sum(
        (
            item.planned_amount - item.settled_amount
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
                "balance": balances.get(account.id, ZERO),
            }
            for account in accounts
        ],
        "transaction_count": len(transactions),
        "period_start": period_start,
        "period_end": today,
    }
