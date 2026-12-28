from dataclasses import replace
from datetime import date
from hashlib import sha256
import json
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dates import business_today
from app.database.session import get_db

from app.modules.finance.service import (
    get_account_balances,
    get_expected_payments,
    get_budget_items,
)

from app.modules.forecasting.engine import (
    FinancialEvent,
    calculate_forecast,
    simulate_payment_delay,
    simulate_multiple_payment_delays,
)

from app.modules.forecasting.combined import optimise
from app.modules.forecasting.mitigation import alternatives
from app.modules.forecasting.schemas import (
    DelayScenarioRequest,
    MultipleDelayScenarioRequest,
)


router = APIRouter()


def build_forecast_events(
    db: Session,
    org_id: int
):

    today = business_today()

    balances = get_account_balances(
        db,
        org_id
    )

    opening_balance = sum(
        balances.values(),
        Decimal("0")
    )

    events = []

    for payment in get_expected_payments(db, org_id):

        if payment.status != "pending":
            continue

        events.append(
            FinancialEvent(
                event_id=payment.id,
                name=payment.source_name,
                event_date=max(
                    today,
                    payment.expected_date
                ),
                amount=payment.remaining_amount,
                event_type="inflow",
            )
        )

    for item in get_budget_items(db, org_id):

        if item.status != "planned":
            continue

        events.append(
            FinancialEvent(
                event_id=-item.id,
                name=item.name,
                event_date=max(
                    today,
                    item.due_date
                ),
                amount=item.remaining_amount,
                event_type="outflow",
                priority=item.priority,
                can_reschedule=item.settled_amount == 0 and item.due_date >= today,
            )
        )

    return opening_balance, events


def run_forecast(db: Session, org_id: int):

    opening_balance, events = build_forecast_events(
        db,
        org_id
    )

    return {"as_of": business_today(), **calculate_forecast(opening_balance, events)}


def run_delay_scenario(
    db: Session,
    org_id: int,
    request: DelayScenarioRequest
):

    opening_balance, events = build_forecast_events(
        db,
        org_id
    )

    try:

        return simulate_payment_delay(
            opening_balance,
            events,
            request.payment_id,
            request.delay_days
        )

    except OverflowError as error:
        raise HTTPException(422, "Revised payment date is outside the supported calendar.") from error
    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )


def run_multiple_delay_scenario(
    db: Session,
    org_id: int,
    request: MultipleDelayScenarioRequest
):

    opening_balance, events = build_forecast_events(
        db,
        org_id
    )

    delays = {
        item.payment_id: item.delay_days
        for item in request.delays
    }

    try:

        events.sort(key=lambda e: e.event_id)
        locks = set(request.locked_bill_ids)
        if not locks <= {-e.event_id for e in events if e.event_type == "outflow"}:
            raise HTTPException(422, "A locked bill is no longer scheduled. Refresh and try again.")
        events = [replace(e, can_reschedule=False) if -e.event_id in locks else e for e in events]
        result = simulate_multiple_payment_delays(
            opening_balance,
            events,
            delays
        )
        result["planning"] = alternatives(opening_balance, events, result, request.max_extension_days)
        plan = result["planning"]
        plan["combined"] = optimise(opening_balance, events, result, request.max_extension_days)
        plan["request"] = request.model_dump()
        # Compare a server-recomputed snapshot on approval, including all dates and amounts.
        snapshot = [org_id, business_today(), opening_balance, [vars(e) for e in events], plan]
        plan["snapshot"] = sha256(json.dumps(snapshot, sort_keys=True, default=str).encode()).hexdigest()
        result["baseline"]["as_of"] = result["scenario"]["as_of"] = business_today()
        return result

    except OverflowError as error:
        raise HTTPException(422, "Revised payment date is outside the supported calendar.") from error
    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error
