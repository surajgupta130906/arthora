from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.modules.forecasting.engine import (
    FinancialEvent,
    simulate_multiple_payment_delays,
)


@pytest.fixture
def demo_events():

    today = date(2026, 12, 17)

    data = [
        (1, "Customer A", 5, "150000", "inflow"),
        (2, "Customer B", 15, "100000", "inflow"),
        (3, "Project Milestone", 25, "75000", "inflow"),
        (-1, "Salaries", 8, "90000", "outflow"),
        (-2, "Inventory", 12, "120000", "outflow"),
        (-3, "Supplier", 20, "60000", "outflow"),
        (-4, "Rent", 22, "25000", "outflow"),
        (-5, "Advertising", 27, "15000", "outflow"),
    ]

    return [
        FinancialEvent(
            event_id=event_id,
            name=name,
            event_date=today + timedelta(days=days),
            amount=Decimal(amount),
            event_type=kind
        )
        for event_id, name, days, amount, kind in data
    ]


def test_multiple_delays(demo_events):

    result = simulate_multiple_payment_delays(
        Decimal("200000"),
        demo_events,
        {1: 39, 2: 46, 3: 32}
    )

    assert result["has_shortage"] is True

    assert result["scenario"]["maximum_funding_gap"] == (
        Decimal("110000")
    )

    assert result["total_delayed_amount"] == (
        Decimal("325000")
    )

    assert len(
        result["scenario"]["affected_obligations"]
    ) == 4


def test_delay_without_shortage(demo_events):

    result = simulate_multiple_payment_delays(
        Decimal("200000"),
        demo_events,
        {2: 49}
    )

    assert result["has_shortage"] is False

    assert result["scenario"]["minimum_balance"] == (
        Decimal("55000")
    )

    assert result["minimum_balance_reduction"] == (
        Decimal("85000")
    )


def test_zero_delays(demo_events):

    result = simulate_multiple_payment_delays(
        Decimal("200000"),
        demo_events,
        {1: 0, 2: 0, 3: 0}
    )

    assert result["baseline"] == result["scenario"]

    assert result["total_delayed_amount"] == Decimal("0")


def test_original_events_unchanged(demo_events):

    original = demo_events.copy()

    simulate_multiple_payment_delays(
        Decimal("200000"),
        demo_events,
        {1: 20, 2: 30}
    )

    assert demo_events == original


@pytest.mark.parametrize(
    "delays",
    [
        {999: 10},
        {1: -5},
        {1: 91},
        {-1: 10},
        {1: 2.5},
    ]
)
def test_invalid_delays(demo_events, delays):

    with pytest.raises(ValueError):

        simulate_multiple_payment_delays(
            Decimal("200000"),
            demo_events,
            delays
        )


def test_staged_collection_preserves_receipt_and_only_requests_incremental_gaps():
    from app.modules.forecasting.mitigation import alternatives
    today = date(2026, 12, 28)
    def event(key, day, amount, kind, priority="normal"):
        return FinancialEvent(key, str(key), today + timedelta(days=day), Decimal(amount), kind, priority)
    schedule = [
        event(1, 5, 100000, "inflow"), event(2, 12, 80000, "inflow"),
        event(-1, 3, 50000, "outflow", "critical"), event(-2, 8, 80000, "outflow", "critical"),
        event(-3, 15, 10000, "outflow", "high"), event(-4, 15, 20000, "outflow", "high"),
    ]
    opening = Decimal(70000)
    result = simulate_multiple_payment_delays(opening, schedule, {1:15, 2:15})
    plan = alternatives(opening, schedule, result, 7)
    assert len(plan["options"]) == 1
    option = plan["options"][0]
    assert option["instalments"] == [
        {"date": today + timedelta(days=8), "amount": 60000},
        {"date": today + timedelta(days=15), "amount": 30000},
    ]
    assert option["remaining_gap"] == 0 and option["closing_balance"] == result["baseline"]["closing_balance"]
    assert alternatives(opening, schedule, simulate_multiple_payment_delays(opening, schedule, {}), 7)["options"] == []
