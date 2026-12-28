"""Read-only comparisons of individual timing changes, never payment instructions."""
from bisect import bisect_right
from dataclasses import replace
from decimal import Decimal

from app.modules.forecasting.engine import FinancialEvent, calculate_forecast


def alternatives(opening: Decimal, events: list[FinancialEvent], result: dict, limit: int) -> dict:
    scenario = result["scenario"]
    first = scenario["first_shortage_date"]
    report = {"extension_days": limit, "options": [], "truncated": False}
    if first is None:
        return report

    dates = {p["payment_id"]: p["revised_date"] for p in result["delayed_payments"]}
    schedule = [replace(e, event_date=dates[e.event_id]) if e.event_type == "inflow"
                and e.event_id in dates else e for e in events]
    arrivals = sorted(e.event_date for e in schedule if e.event_type == "inflow")
    original = {e.event_id: e.event_date for e in events if e.event_type == "inflow"}
    protected = {b["event_id"]: b["unfunded_amount"] for b in scenario["affected_obligations"]}
    gap = scenario["maximum_funding_gap"]
    candidates = {"collect": [], "optional": [], "negotiate": []}

    for index, event in enumerate(schedule):
        if event.event_type == "inflow":
            if original[event.event_id] <= first < event.event_date:
                candidates["collect"].append((index, first))
        elif (limit and event.can_reschedule and event.priority in ("optional", "normal")
              and event.event_date <= first):
            # Move only to a real forecast receipt, within the extension from the bill date.
            following = bisect_right(arrivals, first)
            if following < len(arrivals) and (arrivals[following] - event.event_date).days <= limit:
                kind = "optional" if event.priority == "optional" else "negotiate"
                candidates[kind].append((index, arrivals[following]))

    # Bound the number of full replays. Report the search limit instead of
    # implying global optimality. Every option starts from the same delayed plan.
    for kind, choices in candidates.items():
        choices.sort(key=lambda pair: (-schedule[pair[0]].amount, schedule[pair[0]].event_id))
        if len(choices) > 12:
            report["truncated"] = True
        best = None
        for index, new_date in choices[:12]:
            event = schedule[index]
            amount = event.amount
            changed = schedule.copy()
            instalments = []
            if kind == "collect":
                # Request only each incremental shortfall on the day needed.
                # Keep the rest of this invoice on its delayed arrival date.
                amount = Decimal(0)
                for row in scenario["timeline"]:
                    if row["date"] >= event.event_date or amount == event.amount:
                        break
                    extra = min(event.amount, row["funding_gap"]) - amount
                    if extra <= 0:
                        continue
                    amount += extra
                    if instalments and instalments[-1]["date"] == row["date"]:
                        instalments[-1]["amount"] += extra
                    else:
                        instalments.append({"date": row["date"], "amount": extra})
                if not amount:
                    continue
                changed.pop(index)
                if amount < event.amount:
                    changed.append(replace(event, amount=event.amount - amount))
                for part in instalments:
                    changed.append(replace(event, amount=part["amount"], event_date=part["date"]))
            else:
                changed[index] = replace(event, event_date=new_date)
            trial = calculate_forecast(opening, changed)
            remaining = trial["maximum_funding_gap"]
            next_gap = trial["first_shortage_date"]
            if remaining > gap or (remaining == gap and next_gap and next_gap <= first):
                continue
            if any(b["priority"] in ("critical", "high") and
                   b["unfunded_amount"] > protected.get(b["event_id"], 0)
                   for b in trial["affected_obligations"]):
                continue
            option = {
                "kind": kind, "name": event.name, "amount": amount, "event_id": event.event_id,
                "from_date": event.event_date, "to_date": new_date, "instalments": instalments,
                "remaining_gap": remaining, "gap_reduction": gap - remaining,
                "first_shortage_date": next_gap, "affected": trial["affected_obligations"],
                "closing_balance": trial["closing_balance"],
            }
            rank = (remaining, -next_gap.toordinal() if next_gap else 0, amount)
            if best is None or rank < best[0]:
                best = (rank, option)
        if best:
            report["options"].append(best[1])
    report["options"].sort(key=lambda item: item["remaining_gap"])
    return report
