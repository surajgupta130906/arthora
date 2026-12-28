"""Minimum peak cash shortfall over permitted timing changes, in exact currency."""
from bisect import bisect_right
from collections import defaultdict
from dataclasses import replace
from datetime import date
from decimal import Decimal

from .engine import calculate_forecast


def optimise(opening, events, result, extension):
    scenario = result["scenario"]
    if not scenario["maximum_funding_gap"]:
        return None
    delayed = {p["payment_id"]: p["revised_date"] for p in result["delayed_payments"]}
    arrivals = sorted(set(delayed.get(e.event_id, e.event_date) for e in events if e.event_type == "inflow"))
    # Each earlier receipt or later expense adds cash on exactly one half-open
    # interval, never taking cash from another date. Taking all allowed shifts
    # maximises each day's closing balance simultaneously. Receipts precede bills
    # so the minimum is at opening or a day close. This gives a tight lower
    # bound even for many bills. No subset enumeration or candidate cap needed.
    moves, changes = [], defaultdict(Decimal)
    for e in events:
        start = e.event_date
        if e.event_type == "inflow":
            end = delayed.get(e.event_id, start)
            changes[start] += e.amount
            kind = "collect"
        else:
            end = start
            if e.can_reschedule and e.priority in ("optional", "normal") and extension:
                last = date.fromordinal(min(date.max.toordinal(), start.toordinal() + extension))
                i = bisect_right(arrivals, last)
                if i and arrivals[i-1] > start:
                    end = arrivals[i-1]
            changes[end] -= e.amount
            kind = "optional" if e.priority == "optional" else "negotiate"
        if end > start:
            changes[start] += 0
            changes[end] += 0
            moves.append((kind, e, start, end))
    days = sorted(changes)
    index = {d: i for i, d in enumerate(days)}
    cash, balances = opening, []
    for d in days:
        cash += changes[d]
        balances.append(cash)
    peak = max(Decimal(0), -opening, -min(balances, default=opening))
    first = next((d for d, balance in zip(days, balances) if balance < 0), None)
    old = scenario["maximum_funding_gap"]
    if peak == old and (not first or not scenario["first_shortage_date"] or first <= scenario["first_shortage_date"]):
        return None
    # Remove unnecessary shifts. Leave enough cash for the optimal peak and
    # preserve the first non-covered date. Each interval spans at most 90 days.
    slack = [v if first is None or d < first else v + peak for d, v in zip(days, balances)]
    actions, modified = [], {}
    for kind, e, start, end in sorted(moves, key=lambda m: (m[0] == "collect", m[1].amount, m[1].event_id)):
        lo, hi = index[start], index[end]
        spare = min(slack[lo:hi])
        if spare >= e.amount:
            for j in range(lo, hi):
                slack[j] -= e.amount
            continue
        amount = e.amount
        if kind == "collect":
            amount -= spare
            for j in range(lo, hi):
                slack[j] -= spare
            modified[e.event_id] = [replace(e, amount=amount)]
            if spare:
                modified[e.event_id].append(replace(e, amount=spare, event_date=end))
            before, after = end, start
        else:
            # Prefer an earlier eligible receipt if the later days have room.
            needed = max(j for j in range(lo, hi) if slack[j] < amount)
            after = arrivals[bisect_right(arrivals, days[needed])]
            for j in range(index[after], hi):
                slack[j] -= amount
            before = start
            modified[e.event_id] = [replace(e, event_date=after)]
        actions.append({"kind": kind, "name": e.name, "event_id": e.event_id,
                        "amount": amount, "from_date": before, "to_date": after})
    if not actions:
        return None
    replay = []
    for e in events:
        replay.extend(modified.get(e.event_id, [replace(e, event_date=delayed.get(e.event_id, e.event_date))]))
    trial = calculate_forecast(opening, replay)
    if trial["maximum_funding_gap"] != peak or trial["closing_balance"] != scenario["closing_balance"]:
        raise ValueError("The proposed changes do not reconcile.")
    return {"actions": sorted(actions, key=lambda a: a["to_date"]), "remaining_gap": peak,
            "gap_reduction": old - peak, "first_shortage_date": trial["first_shortage_date"],
            "closing_balance": trial["closing_balance"], "affected": trial["affected_obligations"]}
