"""Train and evaluate on fictional data. Never use this as a validated production model."""
import argparse
import json
from datetime import date
from pathlib import Path

import joblib

from app.modules.intelligence.payments import synthetic_invoices, train_delay_model


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("artifacts/demo-delay-v1.joblib"))
    args = parser.parse_args()
    invoices = synthetic_invoices(date(2024, 1, 1))
    model, metrics = train_delay_model(invoices, date(2024, 10, 1))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, args.output)
    args.output.with_suffix(".metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
