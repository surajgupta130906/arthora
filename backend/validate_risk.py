"""Offline time-based checks. Reads local CSV data only and prints aggregate metrics."""
import argparse
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
from statistics import mean

from app.modules.intelligence.payments import Invoice, VERSION, synthetic_invoices, train_delay_model


def read_history(path: Path, as_of: date):
    required = {"id", "source_name", "issued_date", "due_date", "amount", "received_date", "status"}
    rows, seen = [], set()
    excluded = {"cancelled": 0, "future": 0}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        if not required.issubset(reader.fieldnames or []):
            raise ValueError("Missing required columns. See docs/ITERATION_5.md.")
        for row in reader:
            try:
                key = int(row["id"])
                if key in seen:
                    raise ValueError
                seen.add(key)
                status = row["status"].strip().lower()
                if status == "cancelled":
                    excluded["cancelled"] += 1
                    continue
                if status not in ("pending", "received") or not row["source_name"].strip():
                    raise ValueError
                issued, due = date.fromisoformat(row["issued_date"]), date.fromisoformat(row["due_date"])
                received = date.fromisoformat(row["received_date"]) if row["received_date"] else None
                if (status == "received") != bool(received):
                    raise ValueError
                if issued > as_of:
                    excluded["future"] += 1
                    continue
                amount = Decimal(row["amount"])
                if not amount.is_finite() or amount > Decimal("9999999999999999.99"):
                    raise ValueError
                # A later payment was still outstanding at the snapshot date.
                paid = received if received and received <= as_of else None
                rows.append(Invoice(key, row["source_name"], issued, due, amount, paid))
            except (AttributeError, TypeError, InvalidOperation, ValueError):
                raise ValueError(f"Invalid invoice or duplicate ID at CSV line {reader.line_num}.") from None
    return rows, excluded


def report(path, cutoff, as_of):
    if cutoff >= as_of:
        raise ValueError("The test start must precede the snapshot date.")
    rows, excluded = read_history(path, as_of)
    model, evaluation = train_delay_model(rows, cutoff)
    paid = [i for i in rows if i.paid]
    pending = [i for i in rows if not i.paid and i.issued >= cutoff]
    overdue = [i for i in pending if i.due < as_of]
    # Predict as issued. Do not override a known overdue invoice to 100% late.
    scores = model.predict_pending(overdue, paid)
    n = evaluation["test_count"]

    def combined(metric, probability):
        return (n * evaluation[metric] + sum((1 - s[probability]) ** 2 for s in scores)) / (n + len(scores))

    return {"as_of": as_of.isoformat(), "excluded": excluded, "settled_evaluation": evaluation,
            "test_unresolved": len(pending) - len(overdue), "test_open_overdue": len(overdue),
            "including_overdue_brier": combined("selected_brier", "late_probability"),
            "including_overdue_baseline": combined("baseline_brier", "baseline_probability")}


def benchmark():
    # Fixed, equally weighted fictional businesses, separate from the example seed.
    checks = [train_delay_model(synthetic_invoices(date(2024, 1, 1), seed=seed),
                                date(2024, 10, 1))[1] for seed in range(2000, 2100)]
    return {"version": VERSION, "source": "fictional", "histories": len(checks),
            "receipts_tested": sum(m["test_count"] for m in checks),
            "mean_across_histories": {k: mean(m[k] for m in checks) for k in
                    ("selected_brier", "baseline_brier", "late_days_mae", "baseline_mae")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    parser.add_argument("--cutoff", type=date.fromisoformat)
    parser.add_argument("--as-of", type=date.fromisoformat)
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    if args.benchmark and not any((args.csv, args.cutoff, args.as_of)):
        result = benchmark()
    elif not args.benchmark and all((args.csv, args.cutoff, args.as_of)):
        try:
            result = report(args.csv, args.cutoff, args.as_of)
        except (OSError, UnicodeError, csv.Error):
            parser.error("Could not read a UTF-8 CSV file.")
        except ValueError as error:
            parser.error(str(error))
    else:
        parser.error("Choose --benchmark or supply --csv, --cutoff and --as-of together.")
    print(json.dumps(result, indent=2, allow_nan=False))
