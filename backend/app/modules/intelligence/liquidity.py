"""Monte Carlo liquidity estimates under explicitly supplied payment risks."""
from datetime import timedelta
from decimal import Decimal

import numpy as np

from app.modules.forecasting.engine import FinancialEvent


def simulate_liquidity(opening_balance: Decimal, events: list[FinancialEvent],
                       risks: dict[int, tuple[float, float]], *,
                       simulations: int = 1000, seed: int = 42) -> dict:
    if not opening_balance.is_finite() or not 100 <= simulations <= 10000:
        raise ValueError("Invalid balance or simulation count")
    ids = [e.event_id for e in events]
    inflows = {e.event_id for e in events if e.event_type == "inflow"}
    if len(set(ids)) != len(ids) or not set(risks) <= inflows:
        raise ValueError("Invalid or duplicate event IDs")
    for probability, days in risks.values():
        if not np.isfinite(probability) or not 0 <= probability <= 1 or not np.isfinite(days) or not 1 <= days <= 90:
            raise ValueError("Invalid payment risk")
    rng = np.random.default_rng(seed)
    gaps, closings = [], []
    for _ in range(simulations):
        scheduled = []
        for event in events:
            probability, days = risks.get(event.event_id, (0.0, 1.0))
            delay = min(90, max(1, int(round(rng.gamma(shape=4, scale=days / 4))))) if rng.random() < probability else 0
            scheduled.append((event.event_date + timedelta(days=delay),
                              0 if event.event_type == "inflow" else 1, event.event_id, event))
        balance = opening_balance
        low = balance
        for _, _, _, event in sorted(scheduled):
            balance += event.amount if event.event_type == "inflow" else -event.amount
            low = min(low, balance)
        gaps.append(float(max(Decimal(0), -low)))
        closings.append(float(balance))
    return {
        "shortfall_probability": float(np.mean(np.array(gaps) > 0)),
        "funding_gap_p50": float(np.percentile(gaps, 50)),
        "funding_gap_p90": float(np.percentile(gaps, 90)),
        "closing_balance_p10": float(np.percentile(closings, 10)),
        "closing_balance_p50": float(np.percentile(closings, 50)),
        "simulations": simulations,
        "assumption": "Independent payment delays with gamma-distributed late days",
    }
