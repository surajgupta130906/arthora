"""Joint receipt stress tests. All plans are read-only, in exact ledger currency."""
from collections import defaultdict
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from heapq import heappop, heappush

from app.modules.forecasting.engine import calculate_forecast
from .impact import payment_impacts
from .liquidity import simulate_liquidity


def _pair(receipts, baseline):
    """Find the largest shortfall at a bill while two 15-day delays overlap.

    For each bill only the two largest still missing receipts can maximise
    its funding gap. Expire receipts before processing bills on that date.
    """
    queue, best, pair = [], Decimal(0), ()
    pending = iter(receipts)
    current = next(pending, None)
    for row in baseline["timeline"]:
        if row["type"] != "outflow":
            continue
        day = row["date"]
        while current and current.event_date <= day:
            heappush(queue, (-current.amount, current.event_id, current.event_date))
            current = next(pending, None)
        top = []
        while queue and len(top) < 2:
            entry = heappop(queue)
            if (day - entry[2]).days < 15:
                top.append(entry)
        for entry in top:
            heappush(queue, entry)
        if len(top) == 2:
            shortage = -row["projected_balance"] - top[0][0] - top[1][0]
            if shortage > best:
                best, pair = shortage, (top[0][1], top[1][1])
    return pair


def _collect(opening, stressed, moves, targets, *, longest):
    """Meet each deadline, releasing the advance when its delayed receipt arrives.

    Drawing from the furthest arrival first keeps each rupee available for
    the longest time. Exchanging an earlier expiry for a later one cannot
    hurt any future deadline. The other order is a fallback for comparison.
    """
    pending = iter(moves)
    current = next(pending, None)
    available, expiries, actions = [], [], []
    taken = defaultdict(Decimal)
    balance = Decimal(0)
    for day, target in targets.items():
        while current and current["original_date"] <= day:
            end = current["revised_date"].toordinal()
            rank = (-end, -current["amount"]) if longest else (end, current["amount"])
            heappush(available, (*rank, current["payment_id"], current))
            current = next(pending, None)
        while expiries and expiries[0][0] <= day:
            balance -= heappop(expiries)[1]
        while balance < target:
            _, _, key, item = available[0]
            end = item["revised_date"]
            if end <= day:
                heappop(available)
                continue
            amount = min(target - balance, item["amount"] - taken[key])
            taken[key] += amount
            if taken[key] == item["amount"]:
                heappop(available)
            heappush(expiries, (end, amount))
            balance += amount
            actions.append({"id": key, "name": item["name"], "date": day, "amount": amount})
    # Replay split receipts so an advance never also appears in the final balance.
    replay = []
    sources = {}
    for event in stressed:
        key = event.event_id
        if key in taken:
            sources[key] = event
            if event.amount == taken[key]:
                continue
            event = replace(event, amount=event.amount - taken[key])
        replay.append(event)
    replay.extend(replace(sources[a["id"]], amount=a["amount"], event_date=a["date"]) for a in actions)
    result = calculate_forecast(opening, replay)
    return {"actions": actions, "total": sum(taken.values(), Decimal(0)),
            "remaining_gap": result["maximum_funding_gap"], "closing_balance": result["closing_balance"]}


def _case(opening, events, baseline, moves):
    dates = {m["payment_id"]: m["revised_date"] for m in moves}
    stressed = [replace(e, event_date=dates[e.event_id]) if e.event_id in dates else e for e in events]
    trial = calculate_forecast(opening, stressed)
    original = baseline["maximum_funding_gap"]
    uncovered = {b["event_id"]: b["unfunded_amount"] for b in baseline["affected_obligations"]}
    affected, targets = [], {}
    for row in trial["timeline"]:
        if row["type"] != "outflow" or not row["funding_gap"]:
            continue
        day, amount = row["date"], row["amount"]
        prior = uncovered.get(row["event_id"], Decimal(0))
        # Preserve each bill's original coverage and the existing peak gap.
        # An already completely uncovered bill needs only peak protection.
        allowed = original if prior == amount else prior
        extra = min(amount, row["funding_gap"]) - prior
        if extra > 0:
            affected.append({"name": row["name"], "id": -row["event_id"], "date": day,
                             "priority": row["priority"], "extra_short": extra, "gap": row["funding_gap"]})
        target = row["funding_gap"] - allowed
        if target > 0:
            targets[day] = max(targets.get(day, 0), target)
    plans = []
    if targets:
        for longest in (True, False):
            plan = _collect(opening, stressed, moves, targets, longest=longest)
            if plan["closing_balance"] != baseline["closing_balance"] or plan["remaining_gap"] != original:
                raise ValueError("Joint cash plan does not reconcile")
            if plan not in plans:
                plans.append(plan)
    # Prefer fewer contacts when the two tested plans tie on early cash.
    plans.sort(key=lambda p: (p["total"], len({a["name"] for a in p["actions"]}), len(p["actions"])))
    return {"moves": moves, "affected": affected, "plans": plans,
            "peak_gap": trial["maximum_funding_gap"], "first_need": next(iter(targets), None),
            "extra_gap": trial["maximum_funding_gap"] - original}


def _move(event, arrival):
    return {"payment_id": event.event_id, "name": event.name, "amount": event.amount,
            "original_date": event.event_date, "revised_date": arrival,
            "delay_days": (arrival - event.event_date).days}


def analyse_receipts(opening, events, predictions, due_dates, today, simulations=1000):
    risks = {p["payment_id"]: (p["late_probability"], p["estimated_days_if_late"]) for p in predictions}
    impacts = payment_impacts(opening, events, predictions, due_dates, today)
    args = dict(simulations=simulations, as_of=today, due_dates=due_dates)
    liquidity = simulate_liquidity(opening, events, risks, **args)
    joint = stress_cases(opening, events, impacts)
    if joint and len(risks) >= 2:
        shared = simulate_liquidity(opening, events, risks, shared=True, **args)
        joint["linked"] = {key: shared[key] for key in ("overlap_probability", "shortfall_probability", "mean_gap")}
    return {"impacts": impacts, "liquidity": liquidity, "joint": joint}


def stress_cases(opening, events, impacts):
    """Fixed delays remain available even without enough history to train."""
    receipts = sorted((e for e in events if e.event_type == "inflow"), key=lambda e: (e.event_date, e.event_id))
    if len(receipts) < 2:
        return None
    baseline = calculate_forecast(opening, events)
    cases = {}

    def include(key, moves):
        if len(moves) >= 2:
            cases[key] = _case(opening, events, baseline, moves)

    def shift(event, days):
        return _move(event, event.event_date + timedelta(days=min(days, (date.max - event.event_date).days)))

    pair = _pair(receipts, baseline)
    if pair and len(receipts) > 2:
        include("pair", [shift(e, 15) for e in receipts if e.event_id in pair])
    include("estimated", [_move(e, impacts[e.event_id]["arrival"]) for e in receipts
                          if e.event_id in impacts and impacts[e.event_id]["delay_days"]])
    for key, days in (("all15", 15), ("severe", 90)):
        include(key, [shift(e, days) for e in receipts if e.event_date < date.max])
    if not cases:
        return None
    return {"baseline_gap": baseline["maximum_funding_gap"], "linked": None,
            "cases": cases, "count": len(receipts)}
