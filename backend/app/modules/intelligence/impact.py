"""Single-receipt stress tests with all other dates fixed."""
from bisect import bisect_left
from datetime import date
from decimal import Decimal

from app.modules.forecasting.engine import calculate_forecast


def payment_impacts(opening, events, predictions, due_dates, today):
    """Return a separate conditional scenario per invoice, never a ledger entry.

    Only balances from the scheduled receipt up to (excluding) the delayed
    receipt change. Same-day receipts precede bills. At each bill, request
    only what restores the part of that bill the original plan covered.
    """
    baseline = calculate_forecast(opening, events)
    receipts = {e.event_id: e for e in events if e.event_type == "inflow"}
    bills = [row for row in baseline["timeline"] if row["type"] == "outflow"]
    dates = [row["date"] for row in bills]
    original_gap = baseline["maximum_funding_gap"]
    impacts = {}
    for prediction in predictions:
        key = prediction["payment_id"]
        receipt = receipts[key]
        due = due_dates[key]
        days = round(prediction["estimated_days_if_late"])
        # Delay is measured from the due date, not from a later scheduled date.
        ordinal = max(receipt.event_date.toordinal(), due.toordinal() + days,
                      today.toordinal() + int(due < today))
        arrival = date.fromordinal(min(ordinal, date.max.toordinal()))
        start, end = bisect_left(dates, receipt.event_date), bisect_left(dates, arrival)
        affected, requests = [], []
        requested = Decimal(0)
        peak = original_gap
        lowest = baseline["minimum_balance"]
        for bill in bills[start:end]:
            balance = bill["projected_balance"]
            delayed = balance - receipt.amount
            peak = max(peak, -delayed)
            lowest = min(lowest, delayed)
            previous = min(bill["amount"], max(0, -balance))
            short = min(bill["amount"], max(0, -delayed))
            # Preserve the original peak even if this bill was already fully
            # unfunded. Also protect any portion originally covered on its date.
            target = max(0, -delayed - original_gap)
            if short > previous:
                affected.append({"id": -bill["event_id"], "name": bill["name"],
                                 "date": bill["date"], "priority": bill["priority"],
                                 "extra_short": short - previous})
                target = min(receipt.amount, -delayed)
            if target > requested:
                if requests and requests[-1]["date"] == bill["date"]:
                    requests[-1]["amount"] += target - requested
                else:
                    requests.append({"date": bill["date"], "amount": target - requested})
                requested = target
        impacts[key] = {
            "scheduled": receipt.event_date, "arrival": arrival,
            "delay_days": (arrival - receipt.event_date).days,
            "baseline_gap": original_gap, "peak_gap": peak, "extra_gap": peak - original_gap,
            "lowest_balance": lowest, "affected": affected, "requests": requests,
            "request_total": requested, "remainder": receipt.amount - requested,
        }
    return impacts
