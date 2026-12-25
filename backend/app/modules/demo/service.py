from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dates import business_today
from app.modules.organizations.models import Organization
from app.modules.finance.models import (
    FinancialAccount,
    Transaction,
    ExpectedPayment,
)
from app.modules.budgets.models import BudgetItem


DEMO_NAME = "Sharma Enterprises — Demo"


def seed_demo(db: Session) -> int:

    existing = db.scalar(
        select(Organization).where(
            Organization.name == DEMO_NAME, Organization.is_demo.is_(True)
        )
    )

    if existing:
        return existing.id

    today = business_today()

    organization = Organization(
        name=DEMO_NAME,
        industry="Wholesale and Distribution",
        currency="INR",
        timezone="Asia/Kolkata",
        is_demo=True,
    )

    db.add(organization)
    db.flush()

    org_id = organization.id

    bank = FinancialAccount(
        organization_id=org_id,
        name="Business Current Account",
        account_type="bank",
        opening_balance=Decimal("150000"),
        opening_date=today - timedelta(days=90),
    )

    cash = FinancialAccount(
        organization_id=org_id,
        name="Cash Reserve",
        account_type="cash",
        opening_balance=Decimal("25000"),
        opening_date=today - timedelta(days=90),
    )

    db.add_all([bank, cash])
    db.flush()

    transaction_data = [
        (28, "inflow", "Sales", "85000"),
        (26, "outflow", "Inventory", "45000"),
        (23, "outflow", "Rent", "25000"),
        (21, "inflow", "Sales", "120000"),
        (18, "outflow", "Salaries", "90000"),
        (15, "outflow", "Utilities", "8000"),
        (12, "inflow", "Sales", "65000"),
        (10, "outflow", "Inventory", "55000"),
        (7, "outflow", "Marketing", "12000"),
        (5, "inflow", "Sales", "40000"),
        (2, "outflow", "Maintenance", "10000"),
        (1, "outflow", "Supplier Payment", "40000"),
    ]

    for days, kind, category, amount in transaction_data:

        db.add(
            Transaction(
                organization_id=org_id,
                account_id=bank.id,
                transaction_type=kind,
                category=category,
                amount=Decimal(amount),
                transaction_date=today - timedelta(days=days),
                description=f"Demo {category}",
            )
        )

    payments = [
        ("Customer A", "invoice", "150000", 5),
        ("Customer B", "invoice", "100000", 15),
        ("Project Milestone", "milestone", "75000", 25),
    ]

    for name, source_type, amount, days in payments:

        payment_date = today + timedelta(days=days)

        db.add(
            ExpectedPayment(
                organization_id=org_id,
                source_name=name,
                source_type=source_type,
                amount=Decimal(amount),
                due_date=payment_date,
                expected_date=payment_date,
                status="pending",
            )
        )

    budgets = [
        ("Employee Salaries", "Salaries", "90000", 8, "critical", True),
        ("Inventory Purchase", "Inventory", "120000", 12, "high", False),
        ("Supplier Settlement", "Suppliers", "60000", 20, "high", False),
        ("Office Rent", "Rent", "25000", 22, "critical", True),
        ("Advertising Campaign", "Marketing", "15000", 27, "optional", False),
    ]

    for name, category, amount, days, priority, recurring in budgets:

        db.add(
            BudgetItem(
                organization_id=org_id,
                name=name,
                category=category,
                planned_amount=Decimal(amount),
                due_date=today + timedelta(days=days),
                priority=priority,
                is_recurring=recurring,
                status="planned",
            )
        )

    db.flush()

    return org_id
