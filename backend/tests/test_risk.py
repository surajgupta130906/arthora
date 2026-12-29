from dataclasses import asdict, replace
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.dates import business_today
from app.modules.finance.models import ExpectedPayment
from app.modules.forecasting.engine import FinancialEvent
from app.modules.intelligence.liquidity import simulate_liquidity
from app.modules.intelligence.models import RiskModel, RiskPrediction
from app.modules.intelligence.payments import Invoice, features, synthetic_invoices, train_delay_model
from app.modules.intelligence.workspace import prepare
from app.modules.organizations.models import Membership, MembershipRole
from .test_workspaces import workspace_client, register


def test_model_selection_never_reads_final_test_labels():
    first = date(2022, 1, 1)
    history = synthetic_invoices(first, 700)
    cutoff = first + timedelta(days=560)
    model, metrics = train_delay_model(history, cutoff)
    alternate = [replace(i, paid=i.due) if i.issued >= cutoff else i for i in reversed(history)]
    other, changed = train_delay_model(alternate, cutoff)
    assert asdict(model) == asdict(other)
    assert metrics["validation"] == changed["validation"]
    assert metrics["calibration_count"] >= 12
    assert metrics["test_count"] == 140 and metrics["late_count"] > 0
    assert changed["late_days_mae"] is None and changed["late_count"] == 0
    scores = [model.predict(i, history, i.issued)["late_probability"] for i in history if i.issued >= cutoff]
    labels = [i.paid > i.due for i in history if i.issued >= cutoff]
    assert metrics["selected_brier"] == pytest.approx(sum((p-y)**2 for p,y in zip(scores,labels))/len(labels))
    with pytest.raises(ValueError, match="unique"):
        train_delay_model(history + history[:1], cutoff)


def test_same_day_and_future_labels_do_not_affect_features():
    today = business_today()
    old = Invoice(1, "  Example    Shop ", today-timedelta(days=8), today-timedelta(days=5),
                  Decimal(100), today-timedelta(days=1))
    current = Invoice(2, "example shop", today, today, Decimal(200))
    row = features(current, [old, replace(old, id=3, paid=today)], today)
    assert row["history_count"] == 1 and row["mean_delay"] == 4


def test_cleaning_skips_bad_dates_and_cancelled_rows():
    today = business_today()
    def row(status="received", **changes):
        values = dict(source_name="Shop", issued_date=today, received_date=today, due_date=today, amount=Decimal(10))
        return ExpectedPayment(id=1, status=status, **{**values, **changes})
    history, pending, excluded = prepare([
        row(), row("cancelled"), row(issued_date=None), row(received_date=today+timedelta(days=1)),
        row(due_date=today-timedelta(days=2)), row("pending", received_date=None)
    ], today)
    assert len(history) == len(pending) == 1
    assert excluded == {"missing_dates": 1, "future": 1, "invalid": 1}


def test_horizons_include_deadline_and_do_not_double_count_rescheduling():
    today = business_today()
    events = [FinancialEvent(1, "Receipt", today + timedelta(days=7), Decimal(100), "inflow"),
              FinancialEvent(-1, "Rent", today + timedelta(days=7), Decimal(80), "outflow")]
    result = simulate_liquidity(Decimal(0), events, {1:(1, 20)}, as_of=today)
    curve = result["timeline"]
    assert len(curve) == 61 and curve[7]["scheduled"] == 20 and curve[7]["p50"] == -80
    for point in curve:
        assert point["p10"] <= point["p50"] <= point["p90"]
    for days, summary in result["horizons"].items():
        for band in ["p10", "p50", "p90"]:
            assert summary["closing_balance_" + band] == curve[int(days)][band]
    short = result["horizons"]["7"]
    assert short["closing_balance_p50"] == -80 and short["funding_gap_p90"] == 80
    assert result["horizons"]["60"]["closing_balance_p50"] == 20
    adjusted = simulate_liquidity(Decimal(0), events, {1:(1, 1)}, as_of=today, due_dates={1: today})
    assert adjusted["horizons"]["7"]["closing_balance_p50"] == 20
    assert adjusted["shortfall_probability"] < .01


def test_tracking_registry_isolation_and_reversal(workspace_client, monkeypatch):
    client, factory = workspace_client
    headers, org, user = register(client, "track@example.com", "First")
    outsider, other, _ = register(client, "track2@example.com", "Second")
    path = f"/api/v1/workspaces/{org}/risk-intelligence"
    today = business_today()
    assert client.post(path, headers=outsider).status_code == 404
    assert client.post(path, headers=headers).json()["status"] == "insufficient_data"
    with factory() as db:
        for i in synthetic_invoices(today-timedelta(days=450), 200):
            db.add(ExpectedPayment(organization_id=org, source_name=i.customer, source_type="invoice",
                   amount=i.amount, due_date=i.due, expected_date=i.due, issued_date=i.issued,
                   received_date=i.paid, status="received"))
        pending = ExpectedPayment(organization_id=org, source_name="Customer A", source_type="invoice",
                   amount=100, due_date=today, expected_date=today, issued_date=today, status="pending")
        db.add(pending)
        db.commit()
        pid = pending.id
    preview = client.get(path, headers=headers).json()
    assert preview["registry"]["id"] is None
    first = client.post(path, headers=headers).json()
    assert first["registry"]["id"] and first["monitoring"]["waiting"] == 1
    assert first["payments"] == preview["payments"]
    assert "parameters" not in first
    with monkeypatch.context() as patch:
        def fail(*args):
            pytest.fail("unchanged history must reuse the saved model")
        patch.setattr("app.modules.intelligence.workspace.train_delay_model", fail)
        again = client.post(path, headers=headers).json()
        assert again["registry"]["reused"] and again["payments"] == first["payments"]
        assert again["liquidity"] == first["liquidity"]
    assert client.get(f"/api/v1/workspaces/{other}/risk-intelligence",
                      headers=outsider).json()["monitoring"]["waiting"] == 0
    with factory() as db:
        saved, = db.scalars(select(RiskPrediction).where(RiskPrediction.organization_id == org)).all()
        saved.predicted_on = today - timedelta(days=1)
        item = db.get(ExpectedPayment, pid)
        item.status, item.received_date = "received", today
        db.commit()
    after = client.post(path, headers=headers).json()
    assert after["registry"]["id"] != first["registry"]["id"]
    assert after["monitoring"]["evaluated"] == 1
    assert after["monitoring"]["brier"] == pytest.approx(first["payments"][0]["late_probability"] ** 2)
    with factory() as db:
        assert len(db.scalars(select(RiskModel).where(RiskModel.organization_id == org)).all()) == 2
        item = db.get(ExpectedPayment, pid)
        item.status, item.received_date = "pending", None
        db.query(Membership).filter_by(organization_id=org, user_id=user).update({"role": MembershipRole.VIEWER})
        db.commit()
    assert client.post(path, headers=headers).status_code == 403
    reopened = client.get(path, headers=headers).json()
    assert reopened["registry"]["id"] == first["registry"]["id"]
    assert reopened["monitoring"]["evaluated"] == 0


def test_overdue_receipt_cannot_cover_a_bill_today_by_assumption():
    today = business_today()
    events = [FinancialEvent(1, "Receipt", today, Decimal(100), "inflow"),
              FinancialEvent(-1, "Rent", today, Decimal(80), "outflow")]
    result = simulate_liquidity(Decimal(0), events, {1: (1, 3)}, as_of=today,
                                due_dates={1: today - timedelta(days=90)})
    assert result["timeline"][0]["p50"] == -80
    assert result["horizons"]["7"]["shortfall_probability"] == 1


def test_monitoring_excludes_edited_and_same_day_receipts_and_compares_baseline():
    from app.modules.intelligence.workspace import invoice_key, monitor
    today = business_today()
    history = [Invoice(i, "Shop", today-timedelta(days=10), today, Decimal(10), today)
               for i in range(22)]
    saved = [RiskPrediction(invoice_key=invoice_key(item), predicted_on=today-timedelta(days=2),
                            prediction={"late_probability":.9, "baseline_probability":.2})
             for item in history]
    history[0] = replace(history[0], amount=Decimal(12))
    saved[1].predicted_on = today
    scores = monitor(saved, history, [])
    assert scores["review"] and scores["evaluated"] == 20 and scores["excluded"] == 2
    assert not monitor(saved[3:], history, [])["review"]


@pytest.mark.parametrize("missing", ["both", "predictions", "models"])
def test_unmigrated_workspace_preview_is_read_only(workspace_client, missing):
    client, factory = workspace_client
    headers, org, _ = register(client, "preview@example.com", "Local business")
    path = f"/api/v1/workspaces/{org}/risk-intelligence"
    with factory() as db:
        if missing in ("both", "predictions"):
            RiskPrediction.__table__.drop(db.connection())
        if missing in ("both", "models"):
            RiskModel.__table__.drop(db.connection())
        db.commit()
    empty = client.post(path, headers=headers).json()
    assert empty["status"] == "insufficient_data"
    assert empty["tracking_unavailable"] == "migration_required"
    today = business_today()
    with factory() as db:
        for i in synthetic_invoices(today - timedelta(days=450), 100):
            db.add(ExpectedPayment(organization_id=org, source_name=i.customer, source_type="invoice",
                   amount=i.amount, due_date=i.due, expected_date=i.due, issued_date=i.issued,
                   received_date=i.paid, status="received"))
        db.add(ExpectedPayment(organization_id=org, source_name="Customer A", source_type="invoice",
               amount=100, due_date=today, expected_date=today, issued_date=today, status="pending"))
        db.commit()
    preview = client.post(path, headers=headers).json()
    assert preview["status"] == "estimated"
    assert preview["tracking_unavailable"] == "migration_required"
    assert preview["registry"]["id"] is None and preview["monitoring"] is None
    assert len(preview["payments"]) == 1
    assert client.get(path, headers=headers).json() == preview
    with factory() as db:
        RiskModel.__table__.create(db.connection(), checkfirst=True)
        RiskPrediction.__table__.create(db.connection(), checkfirst=True)
        assert not db.scalars(select(RiskModel)).all()
        assert not db.scalars(select(RiskPrediction)).all()
        db.commit()
    restored = client.post(path, headers=headers).json()
    assert "tracking_unavailable" not in restored
    assert restored["registry"]["id"] and restored["monitoring"]["waiting"] == 1
    assert restored["payments"] == preview["payments"]


def test_early_workspace_has_read_only_joint_stress_without_a_model(workspace_client):
    client, factory = workspace_client
    headers, org, _ = register(client, "joint@example.com", "Joint")
    today = business_today()
    with factory() as db:
        for name in ("One", "Two"):
            db.add(ExpectedPayment(organization_id=org, source_name=name, source_type="invoice",
                   amount=100, due_date=today, expected_date=today, status="pending"))
        db.commit()
    path = f"/api/v1/workspaces/{org}/risk-intelligence"
    preview = client.get(path, headers=headers).json()
    assert preview["status"] == "insufficient_data" and "liquidity" not in preview
    assert preview["joint"]["linked"] is None
    assert set(preview["joint"]["cases"]) == {"all15", "severe"}
    assert client.post(path, headers=headers).json() == preview
    with factory() as db:
        assert db.scalar(select(RiskPrediction)) is None
        assert db.scalar(select(RiskModel)) is None
        assert all(p.expected_date == today for p in db.scalars(select(ExpectedPayment)))
