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


VERSION = "delay-v3"
BASELINE = "customer-baseline-v1"
SMOOTHED = "pooled-customer-v1"
CALIBRATED = "delay-v3-calibrated"
PRIOR_WEIGHT = 4


def customer_key(name):
    return " ".join(name.casefold().split())


def _features(invoice, stats):
    count, late, days = stats
    return {
        "log_amount": float(np.log1p(float(invoice.amount))),
        "terms": (invoice.due - invoice.issued).days,
        "history_count": count, "late_count": late, "late_days": days, "history_strength": min(10, count),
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
    model_weight: float = 1.

    def scores(self, row):
        z = (np.array([row[f] for f in FEATURES]) - self.means) / self.scales
        logit = float(z @ self.weights + self.intercept)
        slope, bias = self.calibration
        probability = _sigmoid(logit * slope + bias)
        baseline = row["late_rate"] if row["history_count"] else self.base_rate
        days = float(z @ self.day_weights + self.day_intercept)
        return logit, probability, baseline, min(90., max(1., days))

    def candidates(self, row):
        logit, calibrated, baseline, ridge = self.scores(row)
        # Four prior observations stabilise thin customer histories. Duration
        # uses late receipts only, rather than treating on-time days as zero.
        pooled = (row["late_count"] + PRIOR_WEIGHT * self.base_rate) / (row["history_count"] + PRIOR_WEIGHT)
        customer = (row["late_days"] + PRIOR_WEIGHT * self.fallback_late_days) / (row["late_count"] + PRIOR_WEIGHT)
        return ({BASELINE: baseline, SMOOTHED: pooled, VERSION: _sigmoid(logit), CALIBRATED: calibrated},
                {"mean": self.fallback_late_days, "ridge": ridge, "customer": min(90., max(1., customer))})

    def predict(self, invoice: Invoice, history: list[Invoice], as_of: date) -> dict:
        # Use the same feature timestamp as the historical replay.
        if as_of < invoice.issued:
            raise ValueError("Prediction predates invoice")
        return self._prediction(invoice, features(invoice, history, invoice.issued))

    def predict_pending(self, pending, history):
        rows = _history_rows(sorted(history + pending, key=lambda i: (i.issued, i.id)))
        return [self._prediction(i, rows[i.id]) for i in pending]

    def _prediction(self, invoice, row):
        probabilities, delays = self.candidates(row)
        return {
            "payment_id": invoice.id,
            "late_probability": _blend(probabilities, self.method, self.model_weight),
            "baseline_probability": probabilities[BASELINE],
            "estimated_days_if_late": delays[self.days_method],
            "history_count": row["history_count"], "prior_late_rate": row["late_rate"],
            "model_version": self.method,
        }


def _fit(observed, rows):
    """Fit at one origin. Every label supplied here predates that origin."""
    if len(observed) < 12:
        return None
    split = observed[3 * len(observed) // 4].issued
    train = [i for i in observed if i.paid < split]
    calibration = [i for i in observed if i.issued >= split]
    if (len(train) < 12 or len(calibration) < 12 or
            any(len({i.paid > i.due for i in block}) < 2 for block in (train, calibration))):
        train, calibration = observed, []
    x = np.array([[rows[i.id][f] for f in FEATURES] for i in train])
    y = np.array([max(0, (i.paid - i.due).days) for i in train])
    late = y > 0
    if late.all() or not late.any():
        return None
    scaler = StandardScaler()
    z = scaler.fit_transform(x)
    classifier = LogisticRegression(max_iter=1000, random_state=42).fit(z, late)
    fallback = min(90., float(y[late].mean()))
    reg = Ridge(alpha=10).fit(z[late], y[late]) if late.sum() >= 5 else None
    model = DelayModel(scaler.mean_.tolist(), scaler.scale_.tolist(), classifier.coef_[0].tolist(),
                       float(classifier.intercept_[0]), reg.coef_.tolist() if reg else [0.] * len(FEATURES),
                       float(reg.intercept_) if reg else fallback, float(late.mean()), fallback, [1., 0.])
    if calibration:
        logits = [[model.scores(rows[i.id])[0]] for i in calibration]
        labels = [i.paid > i.due for i in calibration]
        platt = LogisticRegression(random_state=42).fit(logits, labels)
        if platt.coef_[0, 0] > 0:
            model.calibration = [float(platt.coef_[0, 0]), float(platt.intercept_[0])]
    return model, len(train), len(calibration), reg is not None


def _outcomes(model, rows, items):
    result = []
    for i in items:
        probabilities, delays = model.candidates(rows[i.id])
        days = max(0, (i.paid - i.due).days)
        result.append((days, probabilities, delays))
    return result


def _blend(probabilities, method, weight):
    return weight * probabilities[method] + (1 - weight) * probabilities[BASELINE]


def _losses(outcomes, method, duration, weight=1.):
    if duration:
        return [abs(days - estimates[method]) for days, _, estimates in outcomes if days]
    return [((days > 0) - _blend(probs, method, weight)) ** 2 for days, probs, _ in outcomes]


def _average(values):
    return float(np.mean(values)) if values else None


def _choose(blocks, candidates, default, *, duration=False):
    """A small gain concentrated in one period is not enough to switch."""
    windows = []
    for block in blocks:
        losses = _losses(block, default, duration)
        if losses:
            windows.append((block, losses))
    count = sum(len(losses) for _, losses in windows)
    limited = len(windows) < 2 or count < (6 if duration else 10)
    if not duration and len({d > 0 for block in blocks for d, _, _ in block}) < 2:
        limited = True
    chosen, best = default, 0.
    comparisons = {}
    for method in candidates:
        wins, gains = 0, []
        for block, baseline in windows:
            diff = np.subtract(baseline, _losses(block, method, duration))
            wins += int(diff.sum() > 0)
            gains.extend(diff)
        gain = _average(gains)
        # Paired one-standard-error heuristic, not a statistical significance test.
        margin = float(np.std(gains, ddof=1) / np.sqrt(count)) if count > 1 else None
        comparisons[method] = {"wins": wins, "gain": gain, "margin": margin}
        if (not limited and wins * 2 > len(windows) and gain > max(best, margin)):
            chosen, best = method, gain
    return chosen, {"windows": len(windows), "count": count, "limited": limited,
                    "comparisons": comparisons}


def _metrics(outcomes, method, days_method, weight):
    def loss(name, duration=False):
        return _average(_losses(outcomes, name, duration))
    return {
        "brier": loss(CALIBRATED if method == CALIBRATED else VERSION),
        "baseline_brier": loss(BASELINE), "smoothed_brier": loss(SMOOTHED),
        "selected_brier": _average(_losses(outcomes, method, False, weight)), "late_count": sum(d > 0 for d, _, _ in outcomes),
        "ridge_mae": loss("ridge", True), "baseline_mae": loss("mean", True),
        "customer_mae": loss("customer", True), "late_days_mae": loss(days_method, True),
    }


def _reliability(outcomes, method, weight):
    groups = [[] for _ in range(5)]
    for days, probabilities, _ in outcomes:
        p = _blend(probabilities, method, weight)
        groups[min(4, int(p * 5))].append((p, days > 0))
    return [{"from": index / 5, "count": len(group),
             "predicted": _average([p for p, _ in group]),
             "observed": _average([late for _, late in group])}
            for index, group in enumerate(groups) if group]


def train_delay_model(invoices: list[Invoice], cutoff: date) -> tuple[DelayModel, dict]:
    """Select methods on expanding time windows, then evaluate a frozen pair."""
    if len({i.id for i in invoices}) != len(invoices):
        raise ValueError("Invoice IDs must be unique")
    paid = sorted((i for i in invoices if i.paid), key=lambda i: (i.issued, i.id))
    known = [i for i in paid if i.paid < cutoff]
    test = [i for i in paid if i.issued >= cutoff]
    if len(paid) < 30 or len(known) < 15 or len(test) < 3:
        raise ValueError("Need 30 dated receipts with at least three in a later test period and 15 settled before it.")
    rows = _history_rows(paid)
    fitted = _fit(known, rows)
    if fitted is None:
        raise ValueError("Training requires both late and on-time payments before the test period.")
    model, train_count, calibration_count, has_ridge = fitted
    starts = sorted({known[len(known) * percent // 100].issued for percent in (55, 70, 85)})
    blocks, windows = [], []
    can_calibrate = model.calibration != [1., 0.]
    for start, stop in zip(starts, starts[1:] + [cutoff]):
        history = [i for i in known if i.paid < start]
        targets = [i for i in known if start <= i.issued < stop]
        fit = _fit(history, rows)
        if not fit or not targets:
            continue
        candidate, _, _, ridge = fit
        can_calibrate &= candidate.calibration != [1., 0.]
        has_ridge &= ridge
        blocks.append(_outcomes(candidate, rows, targets))
        windows.append({"start": start.isoformat(), "end_exclusive": stop.isoformat(),
                        "known": len(history), "count": len(targets)})
    validation = [row for block in blocks for row in block]
    if len(validation) < 3:
        raise ValueError("Need more settled invoices across distinct dates before each evaluation period.")

    methods = [SMOOTHED, VERSION] + ([CALIBRATED] if can_calibrate else [])
    model.method, selection = _choose(blocks, methods, BASELINE)
    # A marginal validation win gets a small vote rather than replacing the
    # customer history outright. Freeze this weight before scoring the holdout.
    model.model_weight = 0.
    if model.method != BASELINE:
        evidence = selection["comparisons"][model.method]
        model.model_weight = 1. - evidence["margin"] / evidence["gain"]

    # A partially pooled customer estimate is the simple duration anchor
    # for repeat customers. It equals the global mean for a new customer.
    duration_anchor = "customer"
    durations = ["mean"] + (["ridge"] if has_ridge else [])
    model.days_method, day_selection = _choose(blocks, durations, duration_anchor, duration=True)
    if day_selection["limited"]:
        model.days_method = "mean"
    if model.method != CALIBRATED:
        model.calibration = [1., 0.]
    for window, block in zip(windows, blocks):
        window.update(_metrics(block, model.method, model.days_method, model.model_weight))
    # Only at this point may final-period labels contribute to metrics.
    final = _outcomes(model, rows, test)
    return model, {
        **_metrics(final, model.method, model.days_method, model.model_weight),
        "limited_validation": selection["limited"], "version": VERSION,
        "train_count": train_count, "test_count": len(test), "known_count": len(known),
        "validation_count": len(validation), "calibration_count": calibration_count,
        "excluded_count": len(paid) - train_count - calibration_count - len(test),
        "validation_start": windows[0]["start"], "cutoff": cutoff.isoformat(),
        "validation": _metrics(validation, model.method, model.days_method, model.model_weight),
        "windows": windows, "selection": selection, "days_selection": day_selection,
        "model_weight": model.model_weight, "calibrated": model.method == CALIBRATED, "selected_model": model.method,
        "days_method": model.days_method, "reliability": _reliability(final, model.method, model.model_weight),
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
