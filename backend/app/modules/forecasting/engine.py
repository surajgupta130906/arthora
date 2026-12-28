from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal



PRIORITY = {"critical": 0, "high": 1, "normal": 2, "optional": 3}


@dataclass(frozen=True)
class FinancialEvent:

    event_id: int
    name: str
    event_date: date
    amount: Decimal
    event_type: Literal["inflow", "outflow"]
    priority: str = "normal"
    can_reschedule: bool = False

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
            -1 if event.event_type == "inflow" else PRIORITY.get(event.priority, 2),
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
            "priority": event.priority if event.event_type == "outflow" else None,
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
#########

def simulate_multiple_payment_delays(
    opening_balance: Decimal,
    events: list[FinancialEvent],
    delays: dict[int, int]
) -> dict:

    # Validate payment IDs and delay durations.
    available_payments = {
        event.event_id: event
        for event in events
        if event.event_type == "inflow"
    }

    for payment_id, delay_days in delays.items():

        if payment_id not in available_payments:
            raise ValueError(
                f"Payment {payment_id} not found"
            )

        if type(delay_days) is not int:
            raise ValueError("Delay must be an integer")

        if not 0 <= delay_days <= 90:
            raise ValueError(
                "Delay must be between 0 and 90 days"
            )

    modified_events = []
    delayed_payments = []

    # Create an independent hypothetical schedule.
    for event in events:

        if (
            event.event_type == "inflow"
            and event.event_id in delays
        ):

            delay_days = delays[event.event_id]

            revised_date = (
                event.event_date
                + timedelta(days=delay_days)
            )

            modified_events.append(
                replace(
                    event,
                    event_date=revised_date
                )
            )

            if delay_days > 0:

                delayed_payments.append({
                    "payment_id": event.event_id,
                    "name": event.name,
                    "amount": event.amount,
                    "original_date": event.event_date,
                    "revised_date": revised_date,
                    "delay_days": delay_days
                })

        else:
            modified_events.append(event)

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

    additional_funding_gap = max(
        Decimal("0"),
        scenario["maximum_funding_gap"]
        - baseline["maximum_funding_gap"]
    )

    minimum_balance_reduction = max(
        Decimal("0"),
        baseline["minimum_balance"]
        - scenario["minimum_balance"]
    )

    total_delayed_amount = sum(
        (
            item["amount"]
            for item in delayed_payments
        ),
        Decimal("0")
    )

    return {
        "delayed_payments": delayed_payments,

        "total_delayed_amount": total_delayed_amount,

        "baseline": baseline,

        "scenario": scenario,

        "additional_funding_gap": additional_funding_gap,

        "minimum_balance_reduction": minimum_balance_reduction,

        "newly_affected_obligations": newly_affected,

        "has_shortage": (
            scenario["maximum_funding_gap"] > 0
        )
    }


def simulate_payment_delay(
    opening_balance: Decimal,
    events: list[FinancialEvent],
    payment_id: int,
    delay_days: int
) -> dict:

    # Backward compatibility with the existing API.

    result = simulate_multiple_payment_delays(
        opening_balance,
        events,
        {payment_id: delay_days}
    )

    return {
        "payment_id": payment_id,
        "delay_days": delay_days,
        **result
    }
