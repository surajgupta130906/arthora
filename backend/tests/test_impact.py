from datetime import date, timedelta
from decimal import Decimal

from app.modules.forecasting.engine import FinancialEvent, simulate_multiple_payment_delays
from app.modules.intelligence.impact import payment_impacts

TODAY = date(2026, 12, 29)


def event(key, amount, day, name="Payment"):
    return FinancialEvent(key, name, TODAY + timedelta(days=day), Decimal(amount),
                          "inflow" if key > 0 else "outflow")


def assess(events, cash=0, due=0, days=10):
    predictions = [{"payment_id": 1, "estimated_days_if_late": days}]
    result = payment_impacts(Decimal(cash), events, predictions,
                             {1: TODAY + timedelta(days=due)}, TODAY)[1]
    replay = simulate_multiple_payment_delays(Decimal(cash), events, {1: result["delay_days"]})
    assert replay["scenario"]["maximum_funding_gap"] == result["peak_gap"]
    assert replay["scenario"]["minimum_balance"] == result["lowest_balance"]
    assert replay["additional_funding_gap"] == result["extra_gap"]
    return result


def test_early_request_covers_only_necessary_amount():
    events = [event(1, 100000, 5), event(2, 80000, 12), event(-1, 50000, 3),
              event(-2, 80000, 8, "Staff wages"), event(-3, 30000, 15)]
    result = assess(events, 70000, 5, 10.4)
    assert result["requests"] == [{"date": TODAY + timedelta(days=8), "amount": 60000}]
    assert result["remainder"] == 40000 and result["affected"][0]["name"] == "Staff wages"
    assert len(result["affected"]) == 1
    assert assess(events, 150000, 5)["requests"] == []


def test_multiple_deadlines_consolidate_same_day_and_preserve_existing_gap():
    events = [event(1, 100, 0), event(-1, 30, 0), event(-2, 20, 0),
              event(-3, 70, 4), event(-4, 10, 10)]
    result = assess(events)
    assert [r["amount"] for r in result["requests"]] == [50, 50]
    assert result["baseline_gap"] == 30 and result["peak_gap"] == 120
    assert result["request_total"] == 100 and result["remainder"] == 0
    assert result["affected"][-1]["extra_short"] == 50


def test_existing_unfunded_bill_only_requests_an_increase_in_peak_gap():
    result = assess([event(1, 50, 2), event(-1, 60, 0), event(-2, 10, 4)])
    assert result["extra_gap"] == result["request_total"] == 10
    assert result["affected"] == []


def test_later_expected_date_and_already_overdue():
    result = assess([event(1, 500, 12), event(-1, 500, 13)])
    assert result["delay_days"] == 0 and not result["affected"]
    result = assess([event(1, 100, 0), event(-1, 60, 0)], due=-20)
    assert result["delay_days"] == 1 and result["request_total"] == 60
