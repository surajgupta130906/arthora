from datetime import date
from decimal import Decimal

import pytest

from app.modules.forecasting.engine import (
    FinancialEvent,
    calculate_forecast,
    simulate_payment_delay
)


@pytest.fixture
def events():

    return [
        FinancialEvent(
            1, "Customer A",
            date(2027, 1, 5),
            Decimal("150000"), "inflow"
        ),
        FinancialEvent(
            2, "Employee salaries",
            date(2027, 1, 8),
            Decimal("90000"), "outflow",
            "critical"
        ),
        FinancialEvent(
            3, "Inventory purchase",
            date(2027, 1, 12),
            Decimal("120000"), "outflow",
            "high"
        ),
        FinancialEvent(
            4, "Customer B",
            date(2027, 1, 15),
            Decimal("100000"), "inflow"
        ),
        FinancialEvent(
            5, "Supplier payment",
            date(2027, 1, 20),
            Decimal("60000"), "outflow",
            "high"
        )
    ]


def test_normal_forecast(events):

    result = calculate_forecast(
        Decimal("100000"),
        events
    )

    assert result["closing_balance"] == Decimal("80000")
    assert result["maximum_funding_gap"] == Decimal("0")
    assert result["first_shortage_date"] is None


def test_delayed_payment(events):

    result = simulate_payment_delay(
        Decimal("100000"),
        events,
        payment_id=1,
        delay_days=10
    )

    assert (
        result["scenario"]["maximum_funding_gap"]
        == Decimal("110000")
    )

    assert (
        result["scenario"]["first_shortage_date"]
        == date(2027, 1, 12)
    )


def test_scenario_does_not_modify_original(events):

    simulate_payment_delay(
        Decimal("100000"),
        events,
        payment_id=1,
        delay_days=10
    )

    assert events[0].event_date == date(2027, 1, 5)


def test_empty_forecast():

    result = calculate_forecast(
        Decimal("50000"),
        []
    )

    assert result["closing_balance"] == Decimal("50000")
    assert result["timeline"] == []


def test_invalid_payment_id(events):

    with pytest.raises(ValueError):

        simulate_payment_delay(
            Decimal("100000"),
            events,
            payment_id=999,
            delay_days=5
        )


def test_negative_delay(events):

    with pytest.raises(ValueError):

        simulate_payment_delay(
            Decimal("100000"),
            events,
            payment_id=1,
            delay_days=-5
        )


def test_same_day_receipt_before_expense():

    events = [
        FinancialEvent(
            1, "Rent",
            date(2027, 1, 5),
            Decimal("5000"), "outflow"
        ),
        FinancialEvent(
            2, "Receipt",
            date(2027, 1, 5),
            Decimal("5000"), "inflow"
        )
    ]

    result = calculate_forecast(
        Decimal("0"),
        events
    )

    assert result["maximum_funding_gap"] == Decimal("0")
    assert result["closing_balance"] == Decimal("0")