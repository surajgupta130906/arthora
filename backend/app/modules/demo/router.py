from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.dates import business_today
from app.modules.budgets.variance import monthly_variance
from app.database.session import get_db
from app.modules.organizations.models import Organization

from app.modules.demo.service import DEMO_NAME

from app.modules.finance.service import (
    get_dashboard,
    get_transactions,
    get_expected_payments,
    get_budget_items,
)

from app.modules.forecasting.router import (
    run_forecast,
    run_delay_scenario,
    run_multiple_delay_scenario,
)

from app.modules.forecasting.schemas import (
    DelayScenarioRequest,
    MultipleDelayScenarioRequest,
)


router = APIRouter(
    prefix="/api/v1/demo",
    tags=["Demo Workspace"]
)


def get_demo_org(db: Session) -> Organization:

    organization = db.scalar(
        select(Organization).where(
            Organization.name == DEMO_NAME,
            Organization.is_demo.is_(True),
            Organization.is_active.is_(True)
        )
    )

    if organization is None:

        raise HTTPException(
            status_code=503,
            detail="Demo workspace unavailable"
        )

    return organization


@router.get("/insights")
def insights(db: Session = Depends(get_db)):
    from app.modules.intelligence.insights import business_insights
    return business_insights(db, get_demo_org(db).id, business_today())


@router.get("/budget-variance")
def budget_variance(month: str | None = None, db: Session = Depends(get_db)):
    return monthly_variance(db, get_demo_org(db).id, month)


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):

    organization = get_demo_org(db)

    return {
        "demo_mode": True,
        "organization": organization.name,
        **get_dashboard(db, organization.id)
    }


@router.get("/transactions")
def transactions(db: Session = Depends(get_db)):

    organization = get_demo_org(db)

    return get_transactions(
        db,
        organization.id
    )


@router.get("/expected-payments")
def expected_payments(db: Session = Depends(get_db)):

    organization = get_demo_org(db)

    return get_expected_payments(
        db,
        organization.id
    )


@router.get("/budgets")
def budgets(db: Session = Depends(get_db)):

    organization = get_demo_org(db)

    return get_budget_items(
        db,
        organization.id
    )


@router.get("/forecast")
def forecast(db: Session = Depends(get_db)):

    organization = get_demo_org(db)

    return run_forecast(
        db,
        organization.id
    )


@router.post("/simulate-delay")
def simulate_delay(
    request: DelayScenarioRequest,
    db: Session = Depends(get_db)
):

    organization = get_demo_org(db)

    return run_delay_scenario(
        db,
        organization.id,
        request
    )

@router.post("/simulate-delays")
def simulate_delays(
    request: MultipleDelayScenarioRequest,
    db: Session = Depends(get_db)
):

    organization = get_demo_org(db)

    return run_multiple_delay_scenario(
        db,
        organization.id,
        request
    )


@router.get("/intelligence")
def intelligence(db: Session = Depends(get_db)):
    from datetime import date
    from app.modules.forecasting.router import build_forecast_events
    from app.modules.intelligence.demo import demo_intelligence

    organization = get_demo_org(db)
    opening, events = build_forecast_events(db, organization.id)
    return demo_intelligence(
        business_today(), opening, events, get_expected_payments(db, organization.id)
    )


@router.get("/reports/cash")
def cash(start: date, end: date, account_id: int | None = None, db: Session = Depends(get_db)):
    from app.modules.accounting.reports import cash_report
    return cash_report(db, get_demo_org(db).id, start, end, account_id)


@router.get("/reports/outstanding")
def outstanding(db: Session = Depends(get_db)):
    from app.modules.accounting.reports import open_items
    return open_items(db, get_demo_org(db).id)
