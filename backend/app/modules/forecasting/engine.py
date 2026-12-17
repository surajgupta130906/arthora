from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal


@dataclass(frozen=True)
class FinancialEvent:

    event_id: int
    name: str
    event_date: date
    amount: Decimal
    event_type: Literal["inflow", "outflow"]
    priority: str = "normal"

    def __post_init__(self):
        if not self.amount.is_finite() or self.amount <= 0:
            raise ValueError("Amount must be positive and finite")

        if self.event_type not in ("inflow", "outflow"):
            raise ValueError("Invalid event type")


def calculate_forecast(
    opening_balance: Decimal,
    events: list[FinancialEvent]
) -> dict:

    ordered_events = sorted(
        events,
        key=lambda event: (
            event.event_date,
            0 if event.event_type == "inflow" else 1,
            event.event_id
        )
    )

    balance = opening_balance
    minimum_balance = opening_balance

    total_inflow = Decimal("0")
    total_outflow = Decimal("0")

    first_shortage_date = None
    timeline = []
    affected_obligations = []

    for event in ordered_events:

        previous_balance = balance

        if event.event_type == "inflow":

            balance += event.amount
            total_inflow += event.amount

        else:

            balance -= event.amount
            total_outflow += event.amount

        minimum_balance = min(
            minimum_balance,
            balance
        )

        funding_gap = max(
            Decimal("0"),
            -balance
        )

        if balance < 0:

            if first_shortage_date is None:
                first_shortage_date = event.event_date

            if event.event_type == "outflow":

                affected_obligations.append({
                    "event_id": event.event_id,
                    "name": event.name,
                    "date": event.event_date,
                    "amount": event.amount,
                    "priority": event.priority,
                    "unfunded_amount": min(
                        event.amount,
                        funding_gap
                    )
                })

        timeline.append({
            "event_id": event.event_id,
            "name": event.name,
            "date": event.event_date,
            "type": event.event_type,
            "amount": event.amount,
            "previous_balance": previous_balance,
            "projected_balance": balance,
            "funding_gap": funding_gap
        })

    return {
        "opening_balance": opening_balance,
        "closing_balance": balance,
        "total_inflow": total_inflow,
        "total_outflow": total_outflow,
        "minimum_balance": minimum_balance,
        "maximum_funding_gap": max(
            Decimal("0"),
            -minimum_balance
        ),
        "first_shortage_date": first_shortage_date,
        "affected_obligations": affected_obligations,
        "timeline": timeline
    }


def simulate_payment_delay(
    opening_balance: Decimal,
    events: list[FinancialEvent],
    payment_id: int,
    delay_days: int
) -> dict:

    if delay_days < 0:
        raise ValueError("Delay cannot be negative")

    modified_events = []
    payment_found = False

    for event in events:

        if (
            event.event_id == payment_id
            and event.event_type == "inflow"
        ):

            payment_found = True

            modified_events.append(
                FinancialEvent(
                    event_id=event.event_id,
                    name=event.name,
                    event_date=(
                        event.event_date
                        + timedelta(days=delay_days)
                    ),
                    amount=event.amount,
                    event_type=event.event_type,
                    priority=event.priority
                )
            )

        else:
            modified_events.append(event)

    if not payment_found:
        raise ValueError("Payment not found")

    baseline = calculate_forecast(
        opening_balance,
        events
    )

    scenario = calculate_forecast(
        opening_balance,
        modified_events
    )

    baseline_affected = {
        item["event_id"]
        for item in baseline["affected_obligations"]
    }

    newly_affected = [
        item
        for item in scenario["affected_obligations"]
        if item["event_id"] not in baseline_affected
    ]

    return {
        "payment_id": payment_id,
        "delay_days": delay_days,
        "baseline": baseline,
        "scenario": scenario,
        "additional_funding_gap": max(
            Decimal("0"),
            scenario["maximum_funding_gap"]
            - baseline["maximum_funding_gap"]
        ),
        "newly_affected_obligations": newly_affected
    }