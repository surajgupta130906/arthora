"""Seeded payment-delay scenarios. Forecast horizons include the stated end date."""
from datetime import date, timedelta
from decimal import Decimal

import numpy as np

from app.modules.forecasting.engine import FinancialEvent


def _summary(gaps, closings):
    return {
        "shortfall_probability": float(np.mean(np.array(gaps) > 0)),
        "mean_gap": float(np.mean(gaps)),
        "funding_gap_p50": float(np.percentile(gaps, 50)),
        "funding_gap_p90": float(np.percentile(gaps, 90)),
        "closing_balance_p10": float(np.percentile(closings, 10)),
        "closing_balance_p50": float(np.percentile(closings, 50)),
        "closing_balance_p90": float(np.percentile(closings, 90)),
    }


def simulate_liquidity(opening_balance: Decimal, events: list[FinancialEvent],
                       risks: dict[int, tuple[float, float]], *,
                       simulations: int = 1000, seed: int = 42, as_of: date | None = None,
                       due_dates: dict[int, date] | None = None, shared=False) -> dict:
    if not opening_balance.is_finite() or not 100 <= simulations <= 10000:
        raise ValueError("Invalid balance or simulation count")
    ids = [e.event_id for e in events]
    inflows = {e.event_id for e in events if e.event_type == "inflow"}
    if len(set(ids)) != len(ids) or not set(risks) <= inflows:
        raise ValueError("Invalid or duplicate event IDs")
    rng = np.random.default_rng(seed)
    # Common shock sensitivity: same late/on-time percentile for each invoice.
    # Keep the same duration samples and each invoice's marginal probability.
    common = np.random.default_rng([seed, 1]).random(simulations) if shared else None
    windows_late = []
    scheduled = []
    # Rows are Monte Carlo paths. A final sentinel column absorbs receipts
    # outside the display period. Exact funding gaps are computed below.
    if as_of:
        daily = np.zeros((simulations, 62))
        plan = np.zeros(62)
        start = as_of.toordinal()
        indexes = np.arange(simulations)
    for event in sorted(events, key=lambda e: e.event_id):
        when = event.event_date.toordinal()
        dates = np.full(simulations, when)
        if event.event_id in risks:
            probability, days = risks[event.event_id]
            if not np.isfinite(probability) or not 0 <= probability <= 1 or not np.isfinite(days) or not 1 <= days <= 90:
                raise ValueError("Invalid payment risk")
            # Lateness is measured from the due date. Do not add the same delay
            # twice if a later collection date is already in the ledger.
            due = (due_dates or {}).get(event.event_id, event.event_date).toordinal()
            draws = rng.random(simulations)
            late = (common if shared else draws) < probability
            delays = np.clip(np.rint(rng.gamma(4, days / 4, simulations)), 1, 90).astype(int)
            earliest = when
            if as_of and due < start:
                # A still-unpaid overdue invoice is not guaranteed cash today.
                earliest = max(when, start + 1)
            dates[late] = np.maximum(earliest, due + delays[late])
            windows_late.append((when, dates))
        change = event.amount if event.event_type == "inflow" else -event.amount
        scheduled.append((dates, event.event_type == "outflow", change))
        if as_of:
            daily[indexes, np.clip(dates - start, 0, 61)] += float(change)
            plan[min(61, max(0, when - start))] += float(change)
    # Two funds are simultaneously missing only if their [scheduled, actual)
    # intervals intersect. A receipt on another invoice's start date is available.
    last_arrival = np.zeros(simulations, dtype=int)
    overlaps = np.zeros(simulations, dtype=bool)
    for when, dates in sorted(windows_late, key=lambda row: row[0]):
        overlaps |= (last_arrival > when) & (dates > when)
        last_arrival = np.maximum(last_arrival, dates)
    windows = {n: ([], []) for n in (7, 30, 60)} if as_of else {}
    gaps, closings = [], []
    for index in range(simulations):
        ordered = sorted((dates[index], outgoing, amount) for dates, outgoing, amount in scheduled)
        balance = low = opening_balance
        cursor = 0
        for horizon, (gap, closing) in windows.items():
            end = as_of.toordinal() + horizon
            while cursor < len(ordered) and ordered[cursor][0] <= end:
                balance += ordered[cursor][2]
                low = min(low, balance)
                cursor += 1
            gap.append(float(max(0, -low)))
            closing.append(float(balance))
        for _, _, amount in ordered[cursor:]:
            balance += amount
            low = min(low, balance)
        gaps.append(float(max(0, -low)))
        closings.append(float(balance))
    timeline = []
    if as_of:
        balances = float(opening_balance) + np.cumsum(daily[:, :61], axis=1)
        planned = float(opening_balance) + np.cumsum(plan[:61])
        low, median, high = np.percentile(balances, [10, 50, 90], axis=0)
        timeline = [{"date": (as_of + timedelta(days=n)).isoformat(), "scheduled": float(planned[n]),
                     "p10": float(low[n]), "p50": float(median[n]), "p90": float(high[n])}
                    for n in range(61)]
    return {
        "timeline": timeline,
        **_summary(gaps, closings), "simulations": simulations,
        "horizons": {str(n): _summary(*values) for n, values in windows.items()},
        "overlap_probability": float(np.mean(overlaps)),
        "assumption": ("Shared late-payment draw" if shared else "Independent delays")
                      + ", gamma-distributed late days capped at 90, receipts before bills on the same day.",
    }
