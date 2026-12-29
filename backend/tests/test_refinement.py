from dataclasses import asdict, replace
import csv
from datetime import date, timedelta
from decimal import Decimal
import json

import pytest

from app.modules.intelligence.models import RiskPrediction
from app.modules.intelligence.payments import (
    BASELINE, VERSION, DelayModel, Invoice, _choose, synthetic_invoices, train_delay_model,
)
from app.modules.intelligence.workspace import invoice_key, monitor
from validate_risk import report


START = date(2024, 1, 1)
CUTOFF = date(2024, 10, 1)


def test_time_windows_do_not_leak_and_final_scores_match_inference():
    history = synthetic_invoices(START)
    model, metrics = train_delay_model(history, CUTOFF)
    assert len(metrics["windows"]) == 3
    for window in metrics["windows"]:
        origin = date.fromisoformat(window["start"])
        end = date.fromisoformat(window["end_exclusive"])
        assert origin < end <= CUTOFF
        assert window["known"] == sum(i.paid < origin for i in history)
        assert window["count"] == sum(origin <= i.issued < end and i.paid < CUTOFF for i in history)
    assert sum(w["count"] for w in metrics["windows"]) == metrics["validation_count"]
    assert sum(g["count"] for g in metrics["reliability"]) == metrics["test_count"]
    assert metrics["train_count"] + metrics["calibration_count"] + metrics["test_count"] + metrics["excluded_count"] == len(history)
    errors = []
    for item in history:
        if item.issued >= CUTOFF:
            prediction = model.predict(item, history, item.issued)
            errors.append((prediction["late_probability"] - (item.paid > item.due)) ** 2)
    assert metrics["selected_brier"] == pytest.approx(sum(errors)/len(errors))
    delayed = [replace(item, paid=item.paid + timedelta(days=7)) if item.paid >= CUTOFF else item
               for item in history]
    other, changed = train_delay_model(delayed, CUTOFF)
    assert asdict(model) == asdict(other)
    assert changed["windows"] == metrics["windows"]
    assert changed["test_count"] == metrics["test_count"]


def test_single_period_win_and_one_sided_samples_do_not_replace_baseline():
    def block(p, label):
        return [(label, {BASELINE: .5, VERSION: p}, {})] * 15
    assert _choose([block(0,0), block(.49,1), block(.49,1)], [VERSION], BASELINE)[0] == BASELINE
    assert _choose([block(1,1), block(1,1)], [VERSION], BASELINE)[0] == BASELINE
    assert _choose([block(.8,1), block(.1,0), block(.9,1)], [VERSION], BASELINE)[0] == VERSION


def test_blended_method_is_portable_and_respects_issue_time():
    history = synthetic_invoices(START)
    model, _ = train_delay_model(history, CUTOFF)
    model = replace(model, method=VERSION, model_weight=.4, days_method="customer")
    restored = DelayModel(**json.loads(json.dumps(asdict(model), allow_nan=False)))
    now = START + timedelta(days=500)
    pending = [Invoice(1001, "Customer B", now, now, Decimal(400)),
               Invoice(1002, "New", now, now, Decimal(200))]
    estimates = restored.predict_pending(pending, history)
    assert estimates == [model.predict(i, history, now) for i in pending]
    assert estimates[1]["estimated_days_if_late"] == pytest.approx(model.fallback_late_days)
    assert estimates[0]["late_probability"] == pytest.approx(
        .6 * estimates[0]["baseline_probability"] +
        .4 * replace(model, model_weight=1).predict(pending[0], history, now)["late_probability"])


def test_overdue_is_known_late_without_a_final_delay():
    items = [Invoice(i, "Shop", START, CUTOFF+timedelta(days=i), Decimal(100)) for i in (-1,0,1)]
    predictions = [RiskPrediction(invoice_key=invoice_key(i), predicted_on=START,
                                  prediction={"late_probability":.6, "baseline_probability":.2,
                                              "estimated_days_if_late":4}) for i in items]
    monitored = monitor(predictions, [], items, CUTOFF)
    assert monitored["waiting"] == 3 and monitored["overdue"] == 1
    assert monitored["brier"] is monitored["late_days_mae"] is None
    assert monitored["including_overdue_brier"] == pytest.approx(.16)
    assert monitored["including_overdue_baseline"] == pytest.approx(.64)
    settled = monitor(predictions, [replace(items[0], paid=CUTOFF)], items[1:], CUTOFF)
    assert settled["overdue"] == 0 and settled["waiting"] == 2 and settled["evaluated"] == 1
    assert settled["including_overdue_brier"] == settled["brier"]
    assert settled["late_days_mae"] == 3


def test_offline_snapshot_excludes_unknown_outcomes_and_identifying_fields(tmp_path):
    path = tmp_path / "invoices.csv"
    data = synthetic_invoices(START)
    as_of = max(i.paid for i in data) + timedelta(days=1)
    with path.open("w", newline="") as out:
        write = csv.writer(out).writerow
        write(["id","source_name","issued_date","due_date","amount","received_date","status"])
        for i in data:
            write([i.id,i.customer,i.issued,i.due,i.amount,i.paid,"received"])
        write([1000, "Private", CUTOFF, CUTOFF, 10000, as_of+timedelta(days=1), "received"])
        write([1001, "Private", CUTOFF, as_of, 500, "", "pending"])
        write([1002, "Private", CUTOFF, CUTOFF, 300, "", "cancelled"])
    check = report(path, CUTOFF, as_of)
    assert check["test_open_overdue"] == check["test_unresolved"] == 1
    assert check["excluded"]["cancelled"] == 1
    assert check["settled_evaluation"]["test_count"] == 86
    assert "Private" not in json.dumps(check, allow_nan=False)
    with path.open("a") as out:
        out.write("1000,Private,2024-10-01,2024-10-02,50,,pending\n")
    with pytest.raises(ValueError, match="duplicate ID"):
        report(path, CUTOFF, as_of)
