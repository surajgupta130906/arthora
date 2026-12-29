"""As-of payment features and an explicitly trained delay model."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from math import exp

import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler


@dataclass(frozen=True)
class Invoice:
    id: int
    customer: str
    issued: date
    due: date
    amount: Decimal
    paid: date | None = None

    def __post_init__(self):
        if self.due < self.issued or not self.amount.is_finite() or self.amount <= 0:
            raise ValueError("Invalid invoice dates or amount")
        if self.paid is not None and self.paid < self.issued:
            raise ValueError("Payment predates invoice")


FEATURES = ["log_amount", "terms", "history_strength", "late_rate", "mean_delay"]


VERSION = "delay-v2"


def customer_key(name):
    return " ".join(name.casefold().split())


def _features(invoice, stats):
    count, late, days = stats
    return {
        "log_amount": float(np.log1p(float(invoice.amount))),
        "terms": (invoice.due - invoice.issued).days,
        "history_count": count, "history_strength": min(10, count),
        "late_rate": late / count if count else 0.0,
        "mean_delay": days / count if count else 0.0,
    }


def features(invoice: Invoice, history: list[Invoice], as_of: date) -> dict:
    """Never use another outcome from the day being predicted (no timestamps)."""
    if as_of < invoice.issued:
        raise ValueError("Prediction predates invoice")
    key = customer_key(invoice.customer)
    delays = [max(0, (i.paid - i.due).days) for i in history
              if i.id != invoice.id and customer_key(i.customer) == key and i.paid and i.paid < as_of]
    return _features(invoice, (len(delays), sum(d > 0 for d in delays), sum(delays)))


def _history_rows(items):
    """Walk issue and receipt timelines once. Tied issue dates share a history."""
    outcomes = sorted((i for i in items if i.paid), key=lambda i: i.paid)
    totals = defaultdict(lambda: [0, 0, 0])
    cursor = 0
    rows = {}
    for invoice in items:
        while cursor < len(outcomes) and outcomes[cursor].paid < invoice.issued:
            i = outcomes[cursor]
            delay = max(0, (i.paid - i.due).days)
            stats = totals[customer_key(i.customer)]
            stats[0] += 1
            stats[1] += int(delay > 0)
            stats[2] += delay
            cursor += 1
        rows[invoice.id] = _features(invoice, totals[customer_key(invoice.customer)])
    return rows


def _sigmoid(x):
    return 1 / (1 + exp(-max(-40, min(40, x))))


def _brier(labels, probabilities):
    return float(np.mean(np.square(np.asarray(labels, dtype=float) - probabilities)))


@dataclass
class DelayModel:
    """Portable numeric parameters. Loading a workspace model never executes pickled code."""
    means: list
    scales: list
    weights: list
    intercept: float
    day_weights: list
    day_intercept: float
    base_rate: float
    fallback_late_days: float
    calibration: list
    method: str = VERSION
    days_method: str = "ridge"

    def scores(self, row):
        z = (np.array([row[f] for f in FEATURES]) - self.means) / self.scales
        logit = float(z @ self.weights + self.intercept)
        slope, bias = self.calibration
        probability = _sigmoid(logit * slope + bias)
        baseline = row["late_rate"] if row["history_count"] else self.base_rate
        days = float(z @ self.day_weights + self.day_intercept)
        return logit, probability, baseline, min(90., max(1., days))

    def predict(self, invoice: Invoice, history: list[Invoice], as_of: date) -> dict:
        # Use the same feature timestamp as the historical replay.
        if as_of < invoice.issued:
            raise ValueError("Prediction predates invoice")
        return self._prediction(invoice, features(invoice, history, invoice.issued))

    def predict_pending(self, pending, history):
        rows = _history_rows(sorted(history + pending, key=lambda i: (i.issued, i.id)))
        return [self._prediction(i, rows[i.id]) for i in pending]

    def _prediction(self, invoice, row):
        _, prob, baseline, days = self.scores(row)
        return {
            "payment_id": invoice.id,
            "late_probability": baseline if self.method == "customer-baseline-v1" else prob,
            "baseline_probability": baseline,
            "estimated_days_if_late": days if self.days_method == "ridge" else self.fallback_late_days,
            "history_count": row["history_count"], "prior_late_rate": row["late_rate"],
            "model_version": self.method,
        }


def train_delay_model(invoices: list[Invoice], cutoff: date) -> tuple[DelayModel, dict]:
    """Freeze all choices before evaluating issue dates on or after cutoff."""
    if len({i.id for i in invoices}) != len(invoices):
        raise ValueError("Invoice IDs must be unique")
    paid = sorted((i for i in invoices if i.paid), key=lambda i: (i.issued, i.id))
    earlier = [i for i in paid if i.issued < cutoff]
    test = [i for i in paid if i.issued >= cutoff]
    if len(paid) < 30 or not earlier or len(test) < 3:
        raise ValueError("Need 30 dated receipts with at least three in a later test period.")
    split = earlier[len(earlier) * 3 // 4].issued
    train = [i for i in earlier if i.issued < split and i.paid < split]
    validation = [i for i in earlier if i.issued >= split and i.paid < cutoff]
    if len(train) < 12 or len(validation) < 3:
        raise ValueError("Need more settled invoices across distinct dates before each evaluation period.")
    rows = _history_rows(paid)
    x = np.array([[rows[i.id][f] for f in FEATURES] for i in train])
    y = np.array([max(0, (i.paid - i.due).days) for i in train])
    late = y > 0
    if late.all() or not late.any():
        raise ValueError("Training requires both late and on-time payments in the earliest period.")
    scaler = StandardScaler()
    z = scaler.fit_transform(x)
    classifier = LogisticRegression(max_iter=1000, random_state=42).fit(z, late)
    fallback = min(90., float(y[late].mean()))
    reg = Ridge(alpha=10).fit(z[late], y[late]) if late.sum() >= 5 else None
    model = DelayModel(scaler.mean_.tolist(), scaler.scale_.tolist(), classifier.coef_[0].tolist(),
                       float(classifier.intercept_[0]), reg.coef_.tolist() if reg else [0.] * len(FEATURES),
                       float(reg.intercept_) if reg else fallback, float(late.mean()), fallback, [1., 0.])

    def evaluate(items):
        scores = np.array([model.scores(rows[i.id]) for i in items])
        days = np.array([max(0, (i.paid - i.due).days) for i in items])
        mask = days > 0
        def mae(predictions):
            return float(np.mean(np.abs(days[mask] - predictions[mask]))) if mask.any() else None
        return {
            "brier": _brier(mask, scores[:, 1]),
            "baseline_brier": _brier(mask, scores[:, 2]),
            "ridge_mae": mae(scores[:, 3]),
            "baseline_mae": mae(np.full(len(items), fallback)),
            "late_count": int(mask.sum()),
        }

    # Fit a sigmoid on the early validation block only when both classes are present.
    # Compare calibration, baseline and regressors on the later validation block.
    calibration = validation[:len(validation)//2]
    comparison = [i for i in validation if i.issued > calibration[-1].issued]
    calibration = [i for i in calibration if comparison and i.paid < comparison[0].issued]
    labels = [i.paid > i.due for i in calibration]
    calibrated = False
    if len(labels) >= 12 and len(set(labels)) == 2 and len(comparison) >= 6:
        logits = [[model.scores(rows[i.id])[0]] for i in calibration]
        platt = LogisticRegression(random_state=42).fit(logits, labels)
        raw = evaluate(comparison)
        model.calibration = [float(platt.coef_[0, 0]), float(platt.intercept_[0])]
        if model.calibration[0] > 0 and evaluate(comparison)["brier"] < raw["brier"]:
            calibrated = True
        else:
            model.calibration = [1., 0.]
    else:
        comparison = validation
        calibration = []
    val = evaluate(comparison)
    limited = len(comparison) < 10 or val["late_count"] in (0, len(comparison))
    if limited or val["baseline_brier"] <= val["brier"]:
        model.method = "customer-baseline-v1"
    if not reg or val["late_count"] < 3 or val["baseline_mae"] <= val["ridge_mae"]:
        model.days_method = "mean"
    final = evaluate(test)
    baseline = model.method == "customer-baseline-v1"
    return model, {
        **final, "limited_validation": limited, "version": VERSION, "train_count": len(train), "test_count": len(test),
        "validation_count": len(comparison), "calibration_count": len(calibration),
        "excluded_count": len(paid) - len(train) - len(comparison) - len(calibration) - len(test),
        "validation_start": split.isoformat(), "cutoff": cutoff.isoformat(), "validation": val,
        "calibrated": calibrated and not baseline, "selected_model": model.method,
        "selected_brier": final["baseline_brier" if baseline else "brier"],
        "days_method": model.days_method,
        "late_days_mae": final["ridge_mae" if model.days_method == "ridge" else "baseline_mae"],
    }


def synthetic_invoices(start: date, count: int = 360, seed: int = 42) -> list[Invoice]:
    """Fictional records for development and evaluation only."""
    rng = np.random.default_rng(seed)
    result = []
    for index in range(count):
        customer_index = int(rng.integers(0, 6))
        issued = start + timedelta(days=index)
        terms = int(rng.choice([7, 15, 30]))
        due = issued + timedelta(days=terms)
        late = rng.random() < [0.12, 0.25, 0.4, 0.55, 0.7, 0.82][customer_index]
        delay = int(rng.integers(2, 8 + customer_index * 3)) if late else -int(rng.integers(0, min(terms, 5)))
        result.append(Invoice(index + 1, f"Customer {chr(65 + customer_index)}",
                              issued, due, Decimal(str(int(rng.integers(5000, 150000)))),
                              due + timedelta(days=delay)))
    return result
