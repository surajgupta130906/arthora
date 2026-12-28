"""Descriptive spending analytics and robust, explainable anomaly flags."""
import numpy as np
import pandas as pd


def spending_analytics(records: list[dict]) -> dict:
    """Records contain id, date, category and positive outflow amount."""
    if not records:
        return {"monthly": [], "anomalies": []}
    frame = pd.DataFrame(records)
    frame["date"] = pd.to_datetime(frame["date"], errors="raise")
    frame["amount"] = pd.to_numeric(frame["amount"], errors="raise")
    if frame["date"].isna().any() or not np.isfinite(frame["amount"]).all() or (frame["amount"] <= 0).any():
        raise ValueError("Dates and amounts must be valid")
    frame["month"] = frame["date"].dt.to_period("M").astype(str)
    monthly = frame.groupby(["month", "category"], as_index=False)["amount"].sum()
    flags = []
    for category, group in frame.groupby("category"):
        if len(group) < 5:
            continue
        amounts = group["amount"].to_numpy(dtype=float)
        median = float(np.median(amounts))
        mad = float(np.median(np.abs(amounts - median)))
        if mad == 0:
            continue
        for (_, row), value in zip(group.iterrows(), amounts):
            score = 0.6745 * (value - median) / mad
            if score > 3.5:
                flags.append({"id": int(row["id"]), "category": str(category),
                              "date": row["date"].date(), "median": float(median),
                              "amount": float(value), "robust_z": float(score)})
    return {"monthly": monthly.to_dict("records"), "anomalies": flags}
