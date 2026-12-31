from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine, event
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.modules.organizations.models import Membership, MembershipRole


@compiles(BigInteger, "sqlite")
def sqlite_bigint(_type, compiler, **kw):
    return "INTEGER"


@pytest.fixture
def workspace_client(tmp_path, monkeypatch):
    from app.modules.auth import mail
    monkeypatch.setattr(mail, "LOCAL", tmp_path)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def setup_sqlite(connection, _record):
        connection.create_function("now", 0, lambda: datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"))
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override
    with TestClient(app) as client:
        yield client, factory
    app.dependency_overrides.clear()
    engine.dispose()


def register(client, email, name):
    response = client.post("/api/v1/auth/register", json={
        "email": email, "password": "a long test password",
        "full_name": name, "organization_name": name,
    })
    assert response.status_code == 201, response.text
    from app.modules.auth import mail
    assert response.json()=={"step":"verify"}
    code = mail.mailbox(email.lower(), "verify").read_text()
    result = client.post("/api/v1/auth/login",json={
        "email":email, "password":"a long test password", "email_code":code})
    assert result.status_code==200
    headers = {"Authorization": "Bearer " + result.json()["access_token"]}
    me = client.get("/api/v1/auth/me", headers=headers).json()
    return headers, me["workspaces"][0]["id"], me["id"]


def test_workspace_isolation_and_logout(workspace_client):
    client, _ = workspace_client
    first, org1, _ = register(client, "a@example.com", "A")
    second, org2, _ = register(client, "b@example.com", "B")
    account = {"name": "Bank", "account_type": "bank", "opening_balance": "1000",
               "opening_date": "2026-01-01"}
    url = f"/api/v1/workspaces/{org1}/accounts"
    created = client.post(url, headers=first, json=account)
    assert created.status_code == 201, created.text
    assert client.get(url, headers=second).status_code == 404
    assert client.post(url, headers=second, json=account).status_code == 404
    assert client.get(f"/api/v1/workspaces/{org2}/accounts", headers=second).json() == []
    assert client.post("/api/v1/auth/logout", headers=first).status_code == 204
    assert client.get(url, headers=first).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": "a@example.com", "password": "a long test password"}).status_code == 200


def test_cross_workspace_account_rejected(workspace_client):
    client, _ = workspace_client
    first, org1, _ = register(client, "a@example.com", "A")
    second, org2, _ = register(client, "b@example.com", "B")
    account = client.post(f"/api/v1/workspaces/{org1}/accounts", headers=first, json={
        "name": "Bank", "account_type": "bank", "opening_balance": "1000", "opening_date": "2026-01-01"
    }).json()
    response = client.post(f"/api/v1/workspaces/{org2}/transactions", headers=second, json={
        "account_id": account["id"], "transaction_type": "outflow", "category": "Rent",
        "amount": "100", "transaction_date": "2026-01-02"
    })
    assert response.status_code == 404


def test_viewer_cannot_write(workspace_client):
    client, factory = workspace_client
    headers, org, user = register(client, "a@example.com", "A")
    other, _, other_user = register(client, "b@example.com", "B")
    with factory() as db:
        db.add(Membership(user_id=other_user, organization_id=org, role=MembershipRole.VIEWER))
        db.commit()
    assert client.get(f"/api/v1/workspaces/{org}/accounts", headers=other).status_code == 200
    assert client.post(f"/api/v1/workspaces/{org}/accounts", headers=other, json={
        "name": "Bank", "account_type": "bank", "opening_balance": "0", "opening_date": "2026-01-01"
    }).status_code == 403


def test_risk_requires_dated_history_and_is_scoped(workspace_client):
    client, _ = workspace_client
    headers, org, _ = register(client, "a@example.com", "A")
    other, _, _ = register(client, "b@example.com", "B")
    assert client.get(f"/api/v1/workspaces/{org}/risk-intelligence", headers=headers).json()["status"] == "insufficient_data"
    assert client.get(f"/api/v1/workspaces/{org}/risk-intelligence", headers=other).status_code == 404
    assert client.get(f"/api/v1/workspaces/{org}/analytics", headers=headers).json() == {"monthly": [], "anomalies": []}


def test_registration_cannot_claim_public_demo_by_name(workspace_client):
    client, _ = workspace_client
    from app.modules.demo.service import DEMO_NAME
    headers, org, _ = register(client, "a@example.com", DEMO_NAME)
    assert client.get(f"/api/v1/workspaces/{org}/accounts", headers=headers).status_code == 200
    assert client.get("/api/v1/demo/dashboard").status_code == 503


def test_payment_history_drives_workspace_risk(workspace_client):
    from datetime import date, timedelta
    from app.modules.finance.models import ExpectedPayment
    from app.modules.intelligence.payments import synthetic_invoices

    client, factory = workspace_client
    headers, org, _ = register(client, "a@example.com", "A")
    today = date.today()
    history = synthetic_invoices(today - timedelta(days=450), count=100)
    with factory() as db:
        db.add_all(ExpectedPayment(organization_id=org, source_name=i.customer, source_type="invoice",
                   amount=i.amount, due_date=i.due, expected_date=i.due, issued_date=i.issued,
                   received_date=i.paid, status="received") for i in history)
        db.add(ExpectedPayment(organization_id=org, source_name="Customer A", source_type="invoice",
                   amount=100, due_date=today + timedelta(days=10), expected_date=today + timedelta(days=10),
                   issued_date=today, status="pending"))
        db.commit()
    response = client.get(f"/api/v1/workspaces/{org}/risk-intelligence", headers=headers)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "estimated"
    assert len(result["payments"]) == 1
    assert 0 <= result["liquidity"]["shortfall_probability"] <= 1


def test_csv_import_is_atomic_and_rejects_duplicates(workspace_client):
    client, _ = workspace_client
    headers, org, _ = register(client, "a@example.com", "A")
    account = client.post(f"/api/v1/workspaces/{org}/accounts", headers=headers, json={
        "name": "Bank", "account_type": "bank", "opening_balance": "1000", "opening_date": "2026-01-01"
    }).json()["id"]
    header = "account_id,transaction_type,category,amount,transaction_date\n"
    row = f"{account},outflow,Rent,100,2026-01-02\n"
    url = f"/api/v1/workspaces/{org}/transactions/import"
    assert client.post(url, headers=headers, json={"csv_text": header + row + row}).status_code == 409
    assert client.get(f"/api/v1/workspaces/{org}/transactions", headers=headers).json() == []
    assert client.post(url, headers=headers, json={"csv_text": header + row}).json()["imported"] == 1
    assert client.post(url, headers=headers, json={"csv_text": header + row}).status_code == 409


def test_transaction_and_payment_workflows(workspace_client):
    from datetime import timedelta
    from app.modules.workspace.router import business_today

    client, _ = workspace_client
    headers, org, _ = register(client, "flows@example.com", "Flows")
    base = f"/api/v1/workspaces/{org}"
    today = business_today()
    account = client.post(base + "/accounts", headers=headers, json={
        "name": "Current account", "account_type": "bank", "opening_balance": "10000",
        "opening_date": str(today - timedelta(days=10))
    }).json()
    transaction = {"account_id": account["id"], "transaction_type": "outflow", "category": "Rent",
                   "amount": "1000", "transaction_date": str(today)}
    assert client.post(base + "/transactions", headers=headers, json=transaction).status_code == 201
    transaction["transaction_date"] = str(today + timedelta(days=1))
    assert client.post(base + "/transactions", headers=headers, json=transaction).status_code == 422
    payment = {"source_name": "Customer A", "source_type": "invoice", "amount": "5000",
               "issued_date": str(today), "due_date": str(today + timedelta(days=10)),
               "expected_date": str(today + timedelta(days=10)), "status": "pending"}
    response = client.post(base + "/expected-payments", headers=headers, json=payment)
    assert response.status_code == 201, response.text
    payment["status"] = "received"
    payment["received_date"] = str(today + timedelta(days=1))
    assert client.post(base + "/expected-payments", headers=headers, json=payment).status_code == 422
    payment["received_date"] = str(today)
    payment["posting"] = {"key": "6ea04260-43c2-4422-a1ef-7f1d36ac97ce", "account_id": account["id"],
                          "date_paid": str(today), "amount": 5000, "prior_settled": 0}
    assert client.put(base + f"/expected-payments/{response.json()['id']}", headers=headers,
                      json=payment).status_code == 200


@pytest.fixture
def payment_case(workspace_client):
    from app.core.dates import business_today
    from datetime import timedelta
    from uuid import uuid4
    client, _ = workspace_client
    headers, org, _ = register(client, "cash@example.com", "Cash")
    today = business_today()
    base = f"/api/v1/workspaces/{org}/"
    def call(path, body=None, status=200, method=None):
        response = client.request(method or ("POST" if body else "GET"), base + path,
                                  headers=headers, json=body)
        assert response.status_code == status, response.text
        return response.json() if response.content else None
    account = call("accounts", {"name":"Bank", "account_type":"bank", "opening_balance":50000,
        "opening_date":str(today - timedelta(days=30))}, 201)
    bill = {"name":"Office rent", "planned_amount":10000, "category":"Rent",
            "due_date":str(today + timedelta(days=3))}
    def post(amount=10000, prior=0):
        return {"key":str(uuid4()), "account_id":account["id"], "date_paid":str(today),
                "amount":amount, "prior_settled":prior}
    return call, bill, post


def test_bill_settlement_and_duplicate_guard(payment_case):
    call, bill, post = payment_case
    item = call("budgets", bill, 201)
    path = f"budgets/{item['id']}"
    paid = dict(bill, status="paid", posting=post(4000))
    partial = call(path, paid, method="PUT")
    assert partial["status"] == "planned" and partial["remaining_amount"] == 6000
    call(path, paid, 409, "PUT")
    call(path, dict(paid, posting=post(6100, 4000)), 422, "PUT")
    dash = call("dashboard")
    assert dash["available_cash"] == 46000 and dash["planned_expenses"] == 6000
    assert call("forecast")["closing_balance"] == 40000
    done = dict(paid, posting=post(6000, 4000))
    assert call(path, done, method="PUT")["status"] == "paid"
    call(path, done, 409, "PUT")
    assert call("forecast")["timeline"] == []
    dash = call("dashboard")
    assert dash["available_cash"] == 40000 and dash["projected_balance"] == 40000
    assert dash["expense_categories"] == [{"name":"Rent", "amount":10000}]
    rows = call("transactions")
    assert len(rows) == 2 and all(row["budget_id"] == item["id"] for row in rows)
    call(path, status=409, method="DELETE")
    call(f"transactions/{rows[0]['id']}", status=409, method="DELETE")


def test_new_paid_bill_and_rejected_posts_are_atomic(payment_case):
    from datetime import timedelta
    from app.core.dates import business_today
    call, bill, post = payment_case
    body = dict(bill, status="paid", posting=post())
    for change in ({"account_id":99999}, {"date_paid":str(business_today() + timedelta(days=1))},
                   {"date_paid":str(business_today() - timedelta(days=31))}):
        call("budgets", dict(body, posting={**post(), **change}), 422)
    call("budgets", dict(bill, status="paid"), 422)
    call("budgets", body, 201)
    call("budgets", body, 409)
    assert len(call("budgets")) == len(call("transactions")) == 1
    assert call("dashboard")["total_outflow"] == 10000


def test_partial_customer_receipt_and_history(payment_case):
    call, bill, post = payment_case
    item = {"source_name":"Gupta Stores", "source_type":"invoice", "amount":10000,
            "expected_date":bill["due_date"], "due_date":bill["due_date"],
            "received_date":post()["date_paid"], "status":"received"}
    part = call("expected-payments", dict(item, posting=post(3500)), 201)
    assert part["received_date"] is None and part["status"] == "pending"
    assert call("forecast")["total_inflow"] == 6500
    assert call("dashboard")["available_cash"] == 53500
    full = call(f"expected-payments/{part['id']}",dict(item, posting=post(6500,3500)),method="PUT")
    assert full["received_date"] == item["received_date"] and full["status"] == "received"
    call("expected-payments", dict(item, already_recorded=True), 201)
    assert len(call("transactions")) == 2
    assert call("dashboard")["projected_balance"] == 60000


def test_monthly_bills_preserve_anchor_and_count(payment_case):
    call, bill, _ = payment_case
    call("budgets", dict(bill, is_recurring=True, months=3, due_date="2028-01-31"), 201)
    rows = call("budgets")
    assert sorted(r["due_date"] for r in rows) == ["2028-01-31","2028-02-29","2028-03-31"]
    assert call("forecast")["total_outflow"] == 30000


def test_void_paid_bill_clears_only_linked_expenses(payment_case):
    call, bill, post = payment_case
    posting = post()
    item = call("budgets", dict(bill, status="paid", posting=posting), 201)
    path = f"budgets/{item['id']}"
    manual = {"account_id": posting["account_id"], "category": bill["category"], "amount": 10000,
              "transaction_type": "outflow", "transaction_date": posting["date_paid"], "description": bill["name"]}
    other = call("transactions", manual, 201)
    call(path, status=409, method="DELETE")
    assert call("dashboard")["total_outflow"] == 20000
    assert call(path + "/void", {"confirmed_amount": 10000})["status"] == "voided"
    assert call("budgets")[0]["status"] == "voided"
    assert [row["id"] for row in call("transactions")] == [other["id"]]
    result = call("dashboard")
    assert result["available_cash"] == 40000
    assert result["expense_categories"] == [{"name": "Rent", "amount": 10000}]
    assert call("analytics")["monthly"][0]["amount"] == 10000
    assert call("forecast")["closing_balance"] == 40000
    call(path + "/void", {"confirmed_amount": 10000}, 409)
    call(path, bill, 409, "PUT")
    call("budgets", dict(bill, status="paid", posting=posting), 409)
    assert call("dashboard")["total_outflow"] == 10000


def test_void_multiple_instalments_and_cancel_remainder(payment_case):
    call, bill, post = payment_case
    item = call("budgets", dict(bill, status="paid", posting=post(2500)), 201)
    path = f"budgets/{item['id']}"
    call(path, dict(bill, status="paid", posting=post(1500, 2500)), method="PUT")
    call(path + "/void", {"confirmed_amount": 2500}, 409)
    assert call("dashboard")["planned_expenses"] == 6000
    call(path + "/void", {"confirmed_amount": 4000})
    result = call("dashboard")
    assert result["available_cash"] == 50000 and result["planned_expenses"] == 0
    assert result["expense_categories"] == [] and result["transaction_count"] == 0
    assert call("forecast")["timeline"] == []
    assert call("analytics") == {"monthly": [], "anomalies": []}


def test_void_rejects_unlinked_and_foreign_bills(payment_case, workspace_client):
    call, bill, post = payment_case
    historical = call("budgets", dict(bill, status="paid", already_recorded=True), 201)
    call(f"budgets/{historical['id']}/void", {"confirmed_amount": 10000}, 409)
    item = call("budgets", dict(bill, status="paid", posting=post()), 201)
    client, _ = workspace_client
    other, org, _ = register(client, "other@example.com", "Other")
    response = client.post(f"/api/v1/workspaces/{org}/budgets/{item['id']}/void",
                           headers=other, json={"confirmed_amount": 10000})
    assert response.status_code == 404
    assert call("dashboard")["available_cash"] == 40000


def check_cash_links(call, expected, *, planned=0, pending=0, spent=0):
    """Every representation should reconcile with the same ledger and schedule."""
    accounts = call("accounts")
    assert {a["name"]: a["balance"] for a in accounts} == expected
    summary = call("summary")
    dashboard, forecast = summary["dashboard"], summary["forecast"]
    assert dashboard == call("dashboard")
    assert forecast == call("forecast")
    assert {a["name"]: a["balance"] for a in dashboard["accounts"]} == expected
    cash = sum(expected.values())
    assert dashboard["available_cash"] == forecast["opening_balance"] == cash
    assert dashboard["planned_expenses"] == forecast["total_outflow"] == planned
    assert dashboard["expected_inflow"] == forecast["total_inflow"] == pending
    assert dashboard["projected_balance"] == forecast["closing_balance"] == cash + pending - planned
    assert dashboard["total_outflow"] == sum(c["amount"] for c in dashboard["expense_categories"]) == spent
    return forecast["timeline"]


def test_account_reconciliation_across_mutations_and_import(payment_case):
    from datetime import timedelta
    from app.core.dates import business_today
    call, _, post = payment_case
    today = business_today()
    secondary = {"name": "Cash", "account_type": "cash", "opening_balance": 22000,
                 "opening_date": str(today - timedelta(days=60))}
    account = call("accounts", secondary, 201)
    assert account["balance"] == 22000
    tx = {"account_id": account["id"], "transaction_type": "outflow", "category": "Freight",
          "transaction_date": str(today), "amount": "1500.75"}
    row = call("transactions", tx, 201)
    path = f"transactions/{row['id']}"
    check_cash_links(call, {"Bank": 50000, "Cash": 20499.25}, spent=1500.75)
    assert call("accounts")[1]["opening_balance"] == 22000
    call(path, dict(tx, account_id=post()["account_id"], amount=500), method="PUT")
    check_cash_links(call, {"Bank": 49500, "Cash": 22000}, spent=500)
    call(path, dict(tx, transaction_type="inflow", amount=300), method="PUT")
    check_cash_links(call, {"Bank": 50000, "Cash": 22300})
    call(path, status=204, method="DELETE")
    check_cash_links(call, {"Bank": 50000, "Cash": 22000})
    # Older movements affect cash, but are excluded from 30-day charts.
    csv = ("account_id,transaction_type,category,amount,transaction_date\n"
           f"{account['id']},outflow,Fuel,900,{today - timedelta(days=35)}\n"
           f"{account['id']},inflow,Sales,150,{today}\n")
    call("transactions/import", {"csv_text": csv})
    check_cash_links(call, {"Bank": 50000, "Cash": 21250})
    updated = call(f"accounts/{account['id']}", dict(secondary, opening_balance=20000), method="PUT")
    assert updated["balance"] == 19250
    check_cash_links(call, {"Bank": 50000, "Cash": 19250})


def test_budget_and_receipt_reconcile_after_schedule_and_ledger_changes(payment_case):
    from datetime import timedelta
    from app.core.dates import business_today
    call, bill, post = payment_case
    today = business_today()
    account = call("accounts", {"name": "Cash", "account_type": "cash", "opening_balance": 22000,
                                "opening_date": str(today)}, 201)
    cash = {"Bank": 50000, "Cash": 22000}
    item = call("budgets", bill, 201)
    path = f"budgets/{item['id']}"
    check_cash_links(call, cash, planned=10000)
    changed = dict(bill, planned_amount=14000, due_date=str(today + timedelta(days=14)))
    call(path, changed, method="PUT")
    events = check_cash_links(call, cash, planned=14000)
    assert events[0]["date"] == changed["due_date"]
    call(path, dict(changed, status="cancelled"), method="PUT")
    assert check_cash_links(call, cash) == []
    call(path, status=204, method="DELETE")
    assert check_cash_links(call, cash) == []
    item = call("budgets", changed, 201)
    path = f"budgets/{item['id']}"
    payment = dict(post(4000), account_id=account["id"])
    call(path, dict(changed, status="paid", posting=payment), method="PUT")
    check_cash_links(call, {"Bank": 50000, "Cash": 18000}, planned=10000, spent=4000)
    call(path, dict(changed, status="paid", posting=post(10000, 4000)), method="PUT")
    check_cash_links(call, {"Bank": 40000, "Cash": 18000}, spent=14000)
    call(path + "/void", {"confirmed_amount": 14000})
    check_cash_links(call, cash)
    receipt = {"source_name":"ABC Stores", "source_type":"invoice", "amount":12000,
               "expected_date":changed["due_date"], "due_date":changed["due_date"]}
    invoice = call("expected-payments", receipt, 201)
    check_cash_links(call, cash, pending=12000)
    route = f"expected-payments/{invoice['id']}"
    deposit = dict(post(3000), account_id=account["id"])
    call(route, dict(receipt, received_date=str(today), status="received", posting=deposit), method="PUT")
    check_cash_links(call, {"Bank": 50000, "Cash": 25000}, pending=9000)
    scenario = call("simulate-delays", {"delays":[{"payment_id":invoice["id"],"delay_days":7}]})
    assert scenario["total_delayed_amount"] == 9000
    assert scenario["scenario"]["closing_balance"] == 84000


def test_monthly_comparison_tracks_ledger_dates_void_and_unbudgeted(payment_case):
    from datetime import timedelta
    from app.core.dates import business_today
    call, bill, post = payment_case
    today = business_today()
    last = today.replace(day=1) - timedelta(days=1)
    path = "budget-variance"
    assert call(path)["categories"] == []
    call(path + "?month=2026-13", status=422)
    call(path + "?month=2026-1", status=422)
    item = call("budgets", dict(bill, status="paid", posting=post(4000), due_date=str(today)), 201)
    call("budgets", dict(bill, status="cancelled", due_date=str(today)), 201)
    call("budgets", dict(bill, status="paid", already_recorded=True, due_date=str(last)), 201)
    tx = {"transaction_type":"outflow", "transaction_date":str(today), "category":" rEnT ",
          "amount":6500.25, "account_id":post()["account_id"]}
    call("transactions", tx, 201)
    call("transactions", dict(tx, category="Fuel", amount=500), 201)
    call("transactions", dict(tx, transaction_type="inflow", amount=20000), 201)
    report = call(path)
    assert report["budget"] == 10000 and report["spent"] == 11000.25
    assert report["outstanding"] == 6000 and report["variance"] == -1000.25
    assert report["categories"] == [
        {"category":"Rent","budget":10000,"spent":10500.25,"variance":-500.25,"outstanding":6000},
        {"category":"Fuel","budget":0,"spent":500,"variance":-500,"outstanding":0},
    ]
    previous = call(path + "?month=" + last.isoformat()[:7])
    assert previous["budget"] == 10000 and previous["spent"] == previous["outstanding"] == 0
    call(f"budgets/{item['id']}/void", {"confirmed_amount":4000})
    report = call(path)
    assert report["spent"] == 7000.25 and report["budget"] == report["outstanding"] == 0


def test_budget_month_is_workspace_scoped_and_demo_isolated(workspace_client):
    from app.core.dates import business_today
    from app.modules.demo.service import seed_demo
    client, factory = workspace_client
    with factory() as db:
        seed_demo(db)
        db.commit()
    a, org, _ = register(client, "budget-a@example.com", "First")
    b, other, _ = register(client, "budget-b@example.com", "Second")
    path = f"/api/v1/workspaces/{org}/"
    bill = {"name":"Delivery", "category":"Private category", "planned_amount":200,
            "due_date":str(business_today())}
    assert client.post(path + "budgets", headers=a, json=bill).status_code == 201
    assert client.get(path + "budget-variance", headers=b).status_code in (403, 404)
    assert client.get(f"/api/v1/workspaces/{other}/budget-variance", headers=b).json()["budget"] == 0
    demo = client.get("/api/v1/demo/budget-variance")
    assert demo.status_code == 200 and "Private category" not in demo.text
    assert client.get(path + "budget-variance", headers=a).json()["budget"] == 200


def test_alternative_schedules_keep_cash_and_dates_unchanged(payment_case):
    from app.core.dates import business_today
    from datetime import timedelta
    call, bill, post = payment_case
    day = lambda n: str(business_today() + timedelta(days=n))
    call("budgets", dict(bill, name="Wages", priority="critical", planned_amount=50000), 201)
    call("budgets", dict(bill, name="Posters", priority="optional"), 201)
    call("budgets", dict(bill, name="Stock", priority="normal", planned_amount=5000), 201)
    invoice = call("expected-payments", {"source_name":"ABC", "amount":30000, "source_type":"invoice",
                   "due_date":day(1), "expected_date":day(1)}, 201)
    before = [call(path) for path in ("summary","budgets","expected-payments","transactions")]
    request = {"delays":[{"payment_id":invoice["id"], "delay_days":6}]}
    result = call("simulate-delays", request)
    assert result["scenario"]["maximum_funding_gap"] == 15000
    assert [e["name"] for e in result["scenario"]["timeline"][:3]] == ["Wages","Stock","Posters"]
    options = result["planning"]["options"]
    assert [o["kind"] for o in options] == ["collect", "optional", "negotiate"]
    assert [o["remaining_gap"] for o in options] == [0, 5000, 10000]
    assert all(o["closing_balance"] == 15000 for o in options)
    assert options[0]["amount"] == 15000 and options[0]["to_date"] == day(3)
    assert options[1]["to_date"] == day(7)
    assert options[1]["affected"][0]["name"] == "Stock"
    for limit in [0, 3]:
        fixed = call("simulate-delays", dict(request, max_extension_days=limit))
        assert fixed["planning"]["options"] == options[:1]
    call("simulate-delays", dict(request, max_extension_days=31), 422)
    assert before == [call(path) for path in ("summary","budgets","expected-payments","transactions")]


def test_locked_bills_not_suggested_for_rescheduling(payment_case):
    from app.core.dates import business_today
    from datetime import timedelta
    call, bill, post = payment_case
    today = business_today()
    call("budgets", dict(bill, name="Part paid", status="paid", priority="optional",
                         planned_amount=60000, posting=post(1000)), 201)
    call("budgets", dict(bill, name="Overdue", due_date=str(today - timedelta(days=1))), 201)
    call("budgets", dict(bill, name="Protected", priority="high"), 201)
    payment = call("expected-payments", {"source_name":"ABC", "amount":50000, "source_type":"invoice",
                   "due_date":str(today), "expected_date":str(today)}, 201)
    result = call("simulate-delays", {"delays":[{"payment_id":payment["id"], "delay_days":5}]})
    assert result["scenario"]["maximum_funding_gap"] == 30000
    assert [o["kind"] for o in result["planning"]["options"]] == ["collect"]


def test_category_suggestions_are_private_durable_and_idempotent(workspace_client):
    client, factory = workspace_client
    owner, org, _ = register(client, "owner@example.com", "Owner")
    stranger, other_org, user = register(client, "second@example.com", "Second")
    path = f"/api/v1/workspaces/{org}/categories"
    body = {"movement": "outflow", "name": "  दुकान   खर्च  "}
    assert client.get(path + "?movement=outflow").status_code == 401
    assert client.post(path, headers=stranger, json=body).status_code == 404
    assert client.get(path + "?movement=outflow", headers=stranger).status_code == 404
    assert client.post(path, headers=owner, json=body).json() == {"created": True, "name": "दुकान खर्च"}
    assert client.post(path, headers=owner, json=body).json()["created"] is False
    assert client.post(path, headers=owner, json=dict(body, name="  rEnT ")).json() == {"created": False, "name": "Rent"}
    assert client.get(path + "?movement=inflow", headers=owner).json()["custom"] == []
    assert client.get(f"/api/v1/workspaces/{other_org}/categories?movement=outflow",
                      headers=stranger).json()["custom"] == []
    with factory() as db:
        db.add(Membership(user_id=user, organization_id=org, role=MembershipRole.VIEWER))
        db.commit()
    assert client.get(path + "?movement=outflow", headers=stranger).json()["custom"] == ["दुकान खर्च"]
    assert client.post(path, headers=stranger, json=body).status_code == 403
    for invalid in (dict(body, name="   "), dict(body, name="A"*101), dict(body, movement="transfer")):
        assert client.post(path, headers=owner, json=invalid).status_code == 422


def test_custom_category_reuse_between_bills_transactions_and_import(payment_case):
    from app.core.dates import business_today
    call, bill, post = payment_case
    base = "categories?movement="
    original = call("summary")
    payload = {"name": " Machine   Repair ", "movement": "outflow"}
    assert call("categories", payload) == {"name": "Machine Repair", "created": True}
    assert call("categories", dict(payload, name="MACHINE repair"))["created"] is False
    assert call("summary") == original
    row = call("budgets", dict(bill, category="Machine Repair"), 201)
    call("budgets", dict(bill, category="Packaging"), 201)
    call(f"budgets/{row['id']}", status=204, method="DELETE")
    csv = ("account_id,transaction_type,category,amount,transaction_date\n"
           f"{post()['account_id']},inflow,Commissions,50,{business_today()}\n"
           f"{post()['account_id']},outflow,PACKAGING,25,{business_today()}\n")
    call("transactions/import", {"csv_text": csv})
    assert [c.casefold() for c in call(base+"outflow")["custom"]] == ["machine repair", "packaging"]
    assert call(base+"inflow")["custom"] == ["Commissions"]


def test_adjust_current_balance_and_keep_reporting_separate(payment_case):
    from uuid import uuid4
    from app.core.dates import business_today

    call, bill, post = payment_case
    today = str(business_today())
    secondary = call("accounts", {"name": "Till", "account_type": "cash", "opening_balance": 100,
                                  "opening_date": today}, 201)
    path = f"accounts/{secondary['id']}/adjustments"
    call("transactions", {"account_id": secondary["id"], "transaction_type": "outflow",
                          "category": "Supplies", "amount": "20.25", "transaction_date": today}, 201)
    plans = ["budget-variance", "analytics", "categories?movement=outflow", "categories?movement=inflow"]
    original = [call(p) for p in plans]
    def adjust(mode, amount, expected, after):
        payload = {"mode": mode, "amount": amount, "expected_balance": expected, "key": str(uuid4()),
                   "reason": "Cash count"}
        result = call(path, payload, 201)
        assert result["balance"] == after and result["previous_balance"] == expected
        assert call("accounts")[1]["opening_balance"] == 100
        check_cash_links(call, {"Bank": 50000, "Till": after}, spent=20.25)
        assert call("dashboard")["total_inflow"] == 0
        assert [call(p) for p in plans] == original
        return payload
    first = adjust("set", 90, 79.75, 90)
    call(path, first, 409)
    adjust("subtract", 20, 90, 70)
    adjust("add", 9.75, 70, 79.75)
    call(path, first, 409)  # Retry with the original balance restored must still be rejected.
    adjust("set", 0, 79.75, 0)
    rows = call("transactions")
    assert len(rows) == 5 and not rows[0]["is_adjustment"]
    assert all(row["is_adjustment"] and "posting_key" not in row and "Cash count" in row["description"]
               for row in rows[1:])
    assert rows[-1]["transaction_type"] == "outflow" and rows[-1]["amount"] == 79.75
    entry = f"transactions/{rows[-1]['id']}"
    call(entry, status=409, method="DELETE")
    call(entry, {"account_id": post()["account_id"], "transaction_type":"inflow", "amount": 100,
                 "category":"Sales", "transaction_date":today}, status=409, method="PUT")
    call(f"accounts/{secondary['id']}", status=409, method="DELETE")


def test_adjustment_validates_balance_and_reflects_bill_void(payment_case):
    from uuid import uuid4
    from app.core.dates import business_today

    call, bill, post = payment_case
    account = call("accounts")[0]
    path = f"accounts/{account['id']}/adjustments"
    payload = {"mode": "set", "amount": 0, "expected_balance": 50000, "key": str(uuid4())}
    for invalid in ({"mode":"invalid"}, {"amount":50000}, {"mode":"add","amount":-1},
                    {"mode":"subtract"}, {"amount":"0.00001"}, {"amount":"NaN"}):
        call(path, dict(payload, **invalid), 422)
    paid = call("budgets", dict(bill, status="paid", posting=post()), 201)
    call(path, payload, 409)
    call(f"budgets/{paid['id']}/void", {"confirmed_amount":10000})
    call(path, dict(payload, amount="40.1234"), 201)
    assert call("accounts")[0]["balance"] == 40.1234
    call("transactions", {"account_id": account["id"], "transaction_type":"inflow", "amount": 10,
                         "category":"Sales", "transaction_date":str(business_today())}, 201)
    assert call("accounts")[0]["balance"] == 50.1234
    fields = {k: account[k] for k in ("name", "account_type", "opening_date", "opening_balance")}
    call(f"accounts/{account['id']}", dict(fields, is_active=False), method="PUT")
    call(path, dict(payload, expected_balance="50.1234", key=str(uuid4())), 422)


def test_balance_adjustment_requires_writable_account_in_own_workspace(workspace_client):
    from uuid import uuid4
    from app.core.dates import business_today

    client, factory = workspace_client
    owner, org, _ = register(client, "first@example.com", "First")
    other, other_org, uid = register(client, "next@example.com", "Other")
    base = f"/api/v1/workspaces/{org}/accounts"
    account = client.post(base, headers=owner, json={"name":"Cash", "opening_balance": 100,
        "account_type":"cash", "opening_date":str(business_today())}).json()
    path = f"{base}/{account['id']}/adjustments"
    payload = {"mode":"add", "amount":12, "expected_balance":100, "key":str(uuid4())}
    assert client.post(path, json=payload).status_code == 401
    assert client.post(path, headers=other, json=payload).status_code == 404
    assert client.post(f"/api/v1/workspaces/{other_org}/accounts/{account['id']}/adjustments",
                       headers=other, json=payload).status_code == 404
    with factory() as db:
        db.add(Membership(user_id=uid, organization_id=org, role=MembershipRole.VIEWER))
        db.commit()
    assert client.post(path, headers=other, json=payload).status_code == 403
    assert client.get(base, headers=owner).json()[0]["balance"] == 100


def test_insights_reconcile_exact_periods_and_unusual_expenses(payment_case):
    from datetime import timedelta
    from uuid import uuid4
    from app.core.dates import business_today
    call, bill, post = payment_case
    today = business_today()
    account = post()["account_id"]
    path = f"accounts/{account}/adjustments"
    call(path, {"mode": "set", "key": str(uuid4()), "expected_balance": 50000, "amount": 20000}, 201)
    start = call("insights")
    assert start["monthly"] == [] and start["periods"]["30"]["current"]["count"] == 0
    data = {"transaction_type": "outflow", "account_id": account, "category": "Freight"}
    for offset, value in [(0, 1000), (6, 105), (7, 100), (13, 110), (14, 95), (29, 90), (30, 80)]:
        call("transactions", dict(data, transaction_date=str(today - timedelta(days=offset)), amount=value), 201)
    call("transactions", dict(data, transaction_type="inflow", transaction_date=str(today), amount=2700), 201)
    report = call("insights")
    seven = report["periods"]["7"]
    assert seven["current"] == {"inflow": 2700, "outflow": 1105, "count": 3}
    assert seven["previous"] == {"inflow": 0, "outflow": 210, "count": 2}
    assert seven["buckets"][0]["outflow"] == 105
    assert seven["buckets"][-1]["inflow"] == 2700
    assert report["periods"]["30"]["current"]["outflow"] == call("dashboard")["total_outflow"] == 1500
    assert report["periods"]["30"]["previous"]["outflow"] == 80
    assert sum(m["outflow"] for m in report["monthly"]) == 1580
    assert report["unusual"][0]["median"] == 100 and report["unusual"][0]["date"] == str(today)
    for window in report["periods"].values():
        for field in ("count", "inflow", "outflow"):
            assert sum(row[field] for row in window["buckets"]) == window["current"][field]
    paid = call("budgets", dict(bill, status="paid", posting=post()), 201)
    assert call("insights")["periods"]["7"]["current"]["outflow"] == 11105
    call(f"budgets/{paid['id']}/void", {"confirmed_amount":10000})
    assert call("insights") == report


def test_insights_show_outstanding_receipts_and_payment_history(payment_case):
    from datetime import timedelta
    from app.core.dates import business_today
    call, _, post = payment_case
    def day(offset):
        return str(business_today() + timedelta(days=offset))
    invoice = {"source_name":"Patna Stores", "source_type":"invoice", "amount":10000, "issued_date":day(-15),
               "due_date":day(-3), "expected_date":day(2)}
    overdue = call("expected-payments", invoice, 201)
    call("expected-payments", dict(invoice, due_date=day(7), expected_date=day(7)), 201)
    call("expected-payments", dict(invoice, status="cancelled"), 201)
    call(f"expected-payments/{overdue['id']}", dict(invoice, received_date=day(0), status="received", posting=post(3500)), method="PUT")
    rec = call("insights")["receipts"]
    assert rec["overdue"] == 6500 and rec["outstanding"] == 16500 and rec["due_soon"] == 10000
    assert rec["pending"][0]["days_until_due"] == -3 and not rec["history"]
    call(f"expected-payments/{overdue['id']}", dict(invoice, received_date=day(0), status="received", posting=post(6500,3500)), method="PUT")
    rec = call("insights")["receipts"]
    assert rec["history"] == [{"name":"Patna Stores","paid":1,"late":1,"late_days":3}]
    assert rec["overdue"] == 0 and rec["dated_count"] == 1


def test_insights_are_private_and_demo_is_scoped(workspace_client):
    from app.modules.demo.service import seed_demo
    client, factory = workspace_client
    with factory() as db:
        seed_demo(db)
        db.commit()
    owner, org, _ = register(client, "insights@example.com", "Reports")
    other, _, _ = register(client, "other@example.com", "Other")
    path = f"/api/v1/workspaces/{org}/insights"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=other).status_code == 404
    assert client.get(path, headers=owner).json()["receipts"]["pending"] == []
    assert len(client.get("/api/v1/demo/insights").json()["receipts"]["pending"]) == 3
