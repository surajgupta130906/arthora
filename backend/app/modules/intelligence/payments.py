"""As-of payment features and an explicitly trained delay model."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import brier_score_loss, mean_absolute_error
from sklearn.pipeline import make_pipeline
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


def features(invoice: Invoice, history: list[Invoice], as_of: date) -> dict:
    """Use only payments known by the prediction date, within this workspace."""
    if as_of < invoice.issued:
        raise ValueError("Prediction predates invoice")
    known = [
        item for item in history
        if item.id != invoice.id and item.customer == invoice.customer
        and item.paid is not None and item.paid <= as_of
    ]
    delays = [max(0, (item.paid - item.due).days) for item in known]
    return {
        "log_amount": float(np.log1p(float(invoice.amount))),
        "terms": (invoice.due - invoice.issued).days,
        "history_count": len(delays),
        "history_strength": min(10, len(delays)),
        "late_rate": sum(d > 0 for d in delays) / len(delays) if delays else 0.0,
        "mean_delay": float(np.mean(delays)) if delays else 0.0,
    }


@dataclass
class DelayModel:
    classifier: object
    regressor: object | None
    fallback_late_days: float
    trained_through: date
    base_rate: float
    use_customer_baseline: bool = False
    version: str = "delay-v1"

    def predict(self, invoice: Invoice, history: list[Invoice], as_of: date) -> dict:
        feature_values = features(invoice, history, as_of)
        row = pd.DataFrame([feature_values], columns=FEATURES)
        probability = (feature_values["late_rate"] if feature_values["history_count"]
                       else self.base_rate) if self.use_customer_baseline else float(
                           self.classifier.predict_proba(row)[0, 1])
        days = float(self.regressor.predict(row)[0]) if self.regressor else self.fallback_late_days
        return {
            "payment_id": invoice.id,
            "late_probability": probability,
            "estimated_days_if_late": max(1.0, min(90.0, days)),
            "history_count": int(feature_values["history_count"]),
            "model_version": "customer-baseline-v1" if self.use_customer_baseline else self.version,
        }


def train_delay_model(invoices: list[Invoice], cutoff: date) -> tuple[DelayModel, dict]:
    """Hold out invoices issued on/after cutoff. Training labels must be known before cutoff."""
    if len({i.id for i in invoices}) != len(invoices):
        raise ValueError("Invoice IDs must be unique")
    train = [i for i in invoices if i.issued < cutoff and i.paid is not None and i.paid < cutoff]
    test = [i for i in invoices if i.issued >= cutoff and i.paid is not None]
    if len(train) < 20 or not test:
        raise ValueError("Need at least 20 historical payments and a later holdout")
    def matrix(items):
        return pd.DataFrame([features(i, invoices, i.issued) for i in items], columns=FEATURES)
    def delays(items):
        return np.array([max(0, (i.paid - i.due).days) for i in items])
    x, y = matrix(train), delays(train)
    labels = (y > 0).astype(int)
    if len(np.unique(labels)) < 2:
        raise ValueError("Training requires both late and on-time payments")
    classifier = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=42))
    classifier.fit(x, labels)
    regressor = None
    if sum(labels) >= 5:
        regressor = make_pipeline(StandardScaler(), Ridge(alpha=10))
        regressor.fit(x.loc[labels == 1], y[labels == 1])
    model = DelayModel(classifier, regressor, float(y[labels == 1].mean()), cutoff, float(labels.mean()))
    xt, yt = matrix(test), delays(test)
    probabilities = classifier.predict_proba(xt)[:, 1]
    baseline = np.array([
        (features(i, invoices, i.issued)["late_rate"]
         if features(i, invoices, i.issued)["history_count"] else float(labels.mean()))
        for i in test
    ])
    predicted_days = np.maximum(1, regressor.predict(xt)) if regressor else np.full(len(test), model.fallback_late_days)
    late = yt > 0
    model_brier = float(brier_score_loss(late, probabilities))
    baseline_brier = float(brier_score_loss(late, baseline))
    model.use_customer_baseline = baseline_brier <= model_brier
    return model, {
        "train_count": len(train),
        "test_count": len(test),
        "brier": model_brier,
        "baseline_brier": baseline_brier,
        "selected_model": "customer-baseline-v1" if model.use_customer_baseline else model.version,
        "late_days_mae": float(mean_absolute_error(yt[late], predicted_days[late])) if late.any() else None,
        "cutoff": cutoff.isoformat(),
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
