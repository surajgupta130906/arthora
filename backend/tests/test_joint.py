from datetime import date, timedelta
from decimal import Decimal
from itertools import combinations
from random import Random

from app.modules.forecasting.engine import FinancialEvent, calculate_forecast, simulate_multiple_payment_delays
from app.modules.intelligence.joint import analyse_receipts, _case, _pair, _move
from app.modules.intelligence.liquidity import simulate_liquidity

TODAY = date(2026, 12, 29)


def event(key, amount, day, name="Shop", priority="normal"):
    return FinancialEvent(key, name, TODAY + timedelta(days=day), Decimal(amount),
                          "inflow" if key > 0 else "outflow", priority)


def score(events, cash=0, omit=()):
    due = {e.event_id: e.event_date for e in events if e.event_type == "inflow" and e.event_id not in omit}
    predictions = [{"payment_id": key, "estimated_days_if_late": 10, "late_probability": .5} for key in due]
    return analyse_receipts(Decimal(cash), events, predictions, due, TODAY, 100)


def test_joint_schedule_replays_seeded_overlap_and_alternative():
    events = [event(1, 100000, 5, "Ganga"), event(2, 80000, 12, "Magadh"), event(3, 60000, 18),
              event(4, 40000, 50), event(-1, 50000, 3), event(-2, 80000, 8, "Wages", "critical"),
              event(-3, 30000, 15, "Utility", "high"), event(-4, 70000, 21),
              event(-5, 30000, 30), event(-6, 20000, 45)]
    report = score(events, 70000)
    result = report["joint"]
    assert result["baseline_gap"] == 0
    pair = result["cases"]["pair"]
    assert [m["payment_id"] for m in pair["moves"]] == [1, 2]
    assert pair["peak_gap"] == pair["extra_gap"] == 90000
    assert [(b["name"], b["extra_short"]) for b in pair["affected"]] == [("Wages", 60000), ("Utility", 30000)]
    best, alternate = pair["plans"]
    assert [(a["id"], a["amount"], (a["date"]-TODAY).days) for a in best["actions"]] == [(1, 60000, 8), (1, 30000, 15)]
    assert [a["id"] for a in alternate["actions"]] == [1, 2]
    assert best["total"] == alternate["total"] == 90000
    assert best["remaining_gap"] == alternate["remaining_gap"] == 0
    assert best["closing_balance"] == alternate["closing_balance"] == 70000
    for case in result["cases"].values():
        replay = simulate_multiple_payment_delays(Decimal(70000), events,
                {p["payment_id"]: p["delay_days"] for p in case["moves"]})
        assert case["peak_gap"] == replay["scenario"]["maximum_funding_gap"]
    assert report == score(events[::-1], 70000)


def test_receipt_expiry_precedes_bills_and_existing_gap_is_preserved():
    events = [event(1, "20.01", 0), event(2, 10, 0), event(-1, 40, 0), event(-2, 50, 15)]
    result = score(events)["joint"]["cases"]["all15"]
    assert result["peak_gap"] == Decimal("59.99") and result["extra_gap"] == 0
    assert result["plans"][0]["total"] == Decimal("30.01")
    assert result["plans"][0]["remaining_gap"] == Decimal("59.99")
    assert len(result["affected"]) == 1
    assert result["first_need"] == TODAY


def test_advance_expires_before_another_receipt_slips():
    events = [event(1, 100, 0), event(-1, 70, 0), event(2, 95, 15), event(-2, 90, 15)]
    result = score(events)["joint"]["cases"]["all15"]
    plan = result["plans"][0]
    assert [a["amount"] for a in plan["actions"]] == [70, 60]
    assert plan["total"] == 130 and plan["remaining_gap"] == 0
    assert result["peak_gap"] == 70 and plan["closing_balance"] == 35


def test_score_coverage_no_shortage_and_bills_before_arrival():
    assert score([event(1, 50, 2)])["joint"] is None
    result = score([event(1, 50, 2), event(2, 50, 2), event(-1, 5, 1)], omit=(2,))["joint"]
    assert result["linked"] is None and set(result["cases"]) == {"all15", "severe"}
    assert result["cases"]["severe"]["plans"] == []
    assert result["baseline_gap"] == 5


def test_shared_shock_and_nonoverlapping_delays():
    events = [event(1, 10, 0), event(2, 10, 0), event(-1, 10, 0)]
    args = Decimal(0), events, {1: (.5, 10), 2: (.5, 10)}
    independent = simulate_liquidity(*args, as_of=TODAY)
    shared = simulate_liquidity(*args, as_of=TODAY, shared=True)
    assert .19 < independent["overlap_probability"] < .31
    assert .44 < shared["overlap_probability"] < .56
    assert shared["mean_gap"] == shared["shortfall_probability"] * 10
    assert shared["mean_gap"] > independent["mean_gap"]
    assert simulate_liquidity(Decimal(0), [event(1, 10, 0), event(2, 10, 90)],
                              {1: (1, 90), 2: (1, 90)}, shared=True)["overlap_probability"] == 0


def test_varied_schedules_match_brute_force_and_reconcile():
    rng = Random(52)
    for _ in range(80):
        cash = Decimal(rng.randrange(-50, 100))
        events = [event(i, rng.randrange(1, 100), rng.randrange(30))
                  for i in range(-7, 7) if i]
        baseline = calculate_forecast(cash, events)
        receipts = sorted([e for e in events if e.event_id > 0], key=lambda e: (e.event_date, e.event_id))
        chosen = _pair(receipts, baseline)
        def overlap(keys):
            return max([0] + [sum(e.amount for e in keys) - b["projected_balance"]
                       for b in baseline["timeline"] if b["type"] == "outflow"
                       and all(0 <= (b["date"]-e.event_date).days < 15 for e in keys)])
        assert (overlap([e for e in receipts if e.event_id in chosen]) if chosen else 0) == max(
            overlap(pair) for pair in combinations(receipts, 2))
        moves = [_move(e, e.event_date + timedelta(days=rng.randrange(1, 21))) for e in receipts]
        result = _case(cash, events, baseline, moves)
        for plan in result["plans"]:
            assert plan["remaining_gap"] == baseline["maximum_funding_gap"]
            assert plan["closing_balance"] == baseline["closing_balance"]
            assert plan["total"] >= result["plans"][0]["total"]
            for m in moves:
                parts = [a for a in plan["actions"] if a["id"] == m["payment_id"]]
                assert sum(a["amount"] for a in parts) <= m["amount"]
                assert all(m["original_date"] <= a["date"] < m["revised_date"] for a in parts)


def test_equal_arrival_dates_can_split_requests_without_overcollecting():
    result = score([event(1, 100, 0), event(2, 40, 0), event(-1, 80, 2)])["joint"]["cases"]["all15"]
    first, other = result["plans"]
    assert len(first["actions"]) == 1 and len(other["actions"]) == 2
    assert first["total"] == other["total"] == 80
