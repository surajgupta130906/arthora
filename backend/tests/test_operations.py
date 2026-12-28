from datetime import date, timedelta
from decimal import Decimal
from itertools import product

from app.core.dates import business_today
from app.modules.forecasting.engine import FinancialEvent, simulate_multiple_payment_delays, calculate_forecast
from app.modules.forecasting.combined import optimise
from .test_workspaces import payment_case, workspace_client, register


def day(n):
    return str(business_today() + timedelta(days=n))


def test_reverse_one_instalment_then_void_remaining(payment_case):
    call, bill, post = payment_case
    body = dict(bill, status="paid", posting=post(3000))
    b = call("budgets", body, 201)
    path = f"budgets/{b['id']}"
    call(path, dict(body, posting=post(7000, 3000)), method="PUT")
    tx = call("transactions")[0]
    reverse = f"transactions/{tx['id']}/reverse"
    reason = {"reason":"Wrong account", "confirmed_amount":3000}
    call(reverse, dict(reason, confirmed_amount=500), 409)
    assert call(reverse, reason)["remaining_amount"] == 3000
    call(reverse, reason, 409)
    call("budgets", body, 409)
    assert call("summary")["dashboard"]["available_cash"] == 43000
    assert call("forecast")["total_outflow"] == 3000
    assert call("budget-variance")["spent"] == 7000
    call(path+"/void", {"confirmed_amount":7000})
    assert call("dashboard")["available_cash"] == 50000
    assert not call("transactions")
    events = call("activity")["items"]
    assert events[0]["action"] == "Voided bill" and events[1]["detail"]["reason"] == "Wrong account"
    assert "posting_key" not in str(events)


def test_match_and_reopen_historic_receipt(payment_case):
    call, _, post = payment_case
    p = call("expected-payments", {"source_name":"ABC", "source_type":"invoice", "amount":3500,
        "due_date":day(-2), "expected_date":day(-2), "received_date":day(0),
        "already_recorded":True, "status":"received"}, 201)
    tx = call("transactions", {"account_id":post()["account_id"], "transaction_type":"inflow",
        "amount":3500, "transaction_date":day(0), "category":"Payment"}, 201)
    path = f"transactions/{tx['id']}"
    data = {"reason":"Verified against bank record", "confirmed_amount":3500}
    match = dict(data, kind="expected-payments", source_id=p["id"])
    call(path+"/match", dict(match, confirmed_amount=3000), 409)
    call(path+"/match", match)
    call(path+"/match", match, 409)
    assert call("dashboard")["available_cash"] == 53500
    call(path+"/reverse", data)
    assert call("expected-payments")[0]["received_date"] is None
    assert call("forecast")["total_inflow"] == 3500
    assert call("dashboard")["available_cash"] == 50000


def test_series_anchor_scope_and_rolling(payment_case):
    call, bill, post = payment_case
    call("budgets", dict(bill, is_recurring=True, months=3, due_date="2028-01-31"), 201)
    rows = sorted(call("budgets"), key=lambda r:r["due_date"])
    call(f"budgets/{rows[0]['id']}", dict(bill, due_date="2028-01-31", status="paid", is_recurring=True,
         posting=post(2000)), method="PUT")
    path = f"budgets/{rows[1]['id']}/series"
    patch = {"version":1, "scope":"all", "amount":12000, "name":"Rent", "category":"Office",
             "priority":"high", "day":31, "append_months":2, "rolling":False}
    assert call(path, patch, method="PUT") == {"updated":2, "added":2}
    call(path, patch, 409, "PUT")
    rows = sorted(call("budgets"),key=lambda r:r["due_date"])
    assert [r["due_date"] for r in rows] == ["2028-01-31","2028-02-29","2028-03-31","2028-04-30","2028-05-31"]
    assert rows[0]["planned_amount"] == 10000 and rows[-1]["planned_amount"] == 12000
    assert call(f"budgets/{rows[3]['id']}/series", dict(patch, scope="following", version=2, append_months=0), method="PUT")["updated"] == 2
    legacy = call("budgets", dict(bill, due_date=day(0), is_recurring=True), 201)
    call("series/group", {"ids":[legacy["id"]]})
    call("series/group", {"ids":[legacy["id"]]}, 409)
    assert call(f"budgets/{legacy['id']}/series", dict(patch, append_months=0, rolling=True), method="PUT")["added"] == 11
    assert call("series/roll", method="POST")["added"] == 0


def test_combined_plan_locks_and_approval_history(payment_case):
    call, bill, _ = payment_case
    wages, ads, stock = [call("budgets", dict(bill, name=name, priority=priority, planned_amount=value), 201)
        for name, priority, value in [("Staff","critical",50000), ("Ads","optional",10000), ("Stock","normal",5000)]]
    p = call("expected-payments", {"source_name":"ABC", "amount":30000, "source_type":"invoice",
        "due_date":day(5), "expected_date":day(5)}, 201)
    request = {"delays":[{"payment_id":p["id"], "delay_days":2}]}
    plan = call("simulate-delays", request)["planning"]
    assert plan["combined"]["remaining_gap"] == 0 and len(plan["combined"]["actions"]) == 2
    locked = call("simulate-delays", dict(request, locked_bill_ids=[ads["id"]]))["planning"]
    assert locked["combined"]["remaining_gap"] == 10000
    assert [o["kind"] for o in locked["options"]] == ["negotiate"]
    call("simulate-delays", dict(request, locked_bill_ids=[98765]), 422)
    approval = {"snapshot":plan["snapshot"], "request":request, "choice":"combined"}
    before = call("summary")
    call("approvals", approval, 201)
    call("approvals", approval, 409)
    assert call("summary") == before
    assert len(call("activity?approvals=true")["items"]) == 1
    call("budgets", bill, 201)
    call("approvals", dict(approval,choice="optional"),409)


def test_alerts_update_and_clear(payment_case):
    call, _, post = payment_case
    tx = {"account_id":post()["account_id"], "transaction_type":"outflow", "category":"Parts",
          "amount":3000, "transaction_date":day(0)}
    path = "transactions/" + str(call("transactions", tx, 201)["id"])
    alert, = call("alerts")
    assert not alert["read"]
    for _ in range(2):
        call("alerts/"+alert["id"]+"/read", method="POST")
    assert call("alerts")[0]["read"]
    call(path, dict(tx, amount=3500), method="PUT")
    assert not call("alerts")[0]["read"]
    call(path, method="DELETE", status=204)
    assert call("alerts") == []


def test_private_operations(workspace_client):
    client, _ = workspace_client
    _, org, _ = register(client, "first@example.com", "First")
    other, _, _ = register(client, "second@example.com", "Second")
    path = f"/api/v1/workspaces/{org}/"
    for name in ("alerts","activity"):
        assert client.get(path + name, headers=other).status_code == 404
    for name in ("series/roll","approvals","transactions/1/reverse","transactions/1/match"):
        assert client.post(path + name, json={}, headers=other).status_code == 404


def test_peak_matches_exhaustive_search():
    from dataclasses import replace
    import random
    rng = random.Random(45)
    start = date(2026,12,1)
    for _ in range(40):
        opening = Decimal(rng.randrange(0, 90))
        events = [FinancialEvent(i, str(i), start+timedelta(days=rng.randrange(1,7)),
                  Decimal(rng.randrange(10,60)), "outflow" if i<0 else "inflow",
                  "normal" if i!=-1 else "critical", i < -1) for i in (1,2,-1,-2,-3,-4)]
        result = simulate_multiple_payment_delays(opening, events, {1:4,2:3})
        arrivals = [e["revised_date"] for e in result["delayed_payments"]]
        choices = [[e, replace(e,event_date=arrivals[i])] if i<2 else [e]+[
            replace(e,event_date=d) for d in arrivals if e.can_reschedule and 0 < (d-e.event_date).days <= 5]
            for i,e in enumerate(events)]
        expected = min(calculate_forecast(opening, list(combo))["maximum_funding_gap"] for combo in product(*choices))
        best = optimise(opening, events, result, 5) or result["scenario"]
        assert best.get("remaining_gap",best.get("maximum_funding_gap")) == expected


def test_monthly_cursor_never_recreates_deleted_or_past_bills(payment_case, monkeypatch):
    from app.modules.workspace import series
    call, bill, _ = payment_case
    monkeypatch.setattr(series, "business_today", lambda:date(2027,1,12))
    record = call("budgets", dict(bill, due_date="2025-07-31", is_recurring=True, months=2), 201)
    patch = {"version":1, "scope":"new", "amount":200, "name":"Rent", "category":"Office",
             "priority":"normal", "day":31, "append_months":0, "rolling":True}
    path = f"budgets/{record['id']}/series"
    assert call(path, patch, method="PUT")["added"] == 12
    latest = max(call("budgets"),key=lambda b:b["due_date"])
    assert latest["due_date"] == "2027-12-31"
    call(f"budgets/{latest['id']}", method="DELETE", status=204)
    call(path, dict(patch,version=2), 409, "PUT")
    assert call("series/roll", method="POST")["added"] == 0
    monkeypatch.setattr(series, "business_today", lambda:date(2027,2,1))
    assert call("series/roll", method="POST")["added"] == 1
    assert max(b["due_date"] for b in call("budgets")) == "2028-01-31"
    # February is already planned. March should still be generated.
    call("budgets", dict(bill, name="Rent", category="Office", planned_amount=200, due_date="2028-02-29"), 201)
    monkeypatch.setattr(series, "business_today", lambda:date(2027,4,1))
    assert call("series/roll", method="POST")["added"] == 1
    dates = [b["due_date"] for b in call("budgets")]
    assert dates.count("2028-02-29") == dates.count("2028-03-31") == 1
    assert call("series/roll", method="POST")["added"] == 0


def test_viewer_can_read_but_cannot_change_or_approve(workspace_client):
    from app.modules.organizations.models import Membership, MembershipRole
    client, factory = workspace_client
    owner, org, user = register(client, "readonly@example.com", "Viewer")
    with factory() as db:
        db.query(Membership).filter_by(organization_id=org,user_id=user).update({"role":MembershipRole.VIEWER})
        db.commit()
    prefix = f"/api/v1/workspaces/{org}/"
    assert client.get(prefix+"activity",headers=owner).status_code == 200
    for endpoint in ("approvals", "transactions/1/reverse", "transactions/1/match", "series/group", "series/roll"):
        assert client.post(prefix+endpoint, headers=owner, json={}).status_code == 403


def _manual(call, post, amount, direction="outflow", offset=0):
    record = call("transactions", {"account_id": post()["account_id"], "transaction_type": direction,
        "category": "Rent" if direction == "outflow" else "Sales", "transaction_date": day(offset),
        "amount": amount}, 201)
    return f"transactions/{record['id']}"


def test_match_planned_bill_partial_and_full_without_reposting(payment_case):
    call, bill, post = payment_case
    bill = dict(bill, due_date=day(0))
    target = call("budgets", bill, 201)
    first = _manual(call, post, 4000)
    choice, = call(first + "/matches")["choices"]
    assert choice["partial"] and choice["remaining"] == 6000
    payload = {"kind":"budgets", "source_id":target["id"], "confirmed_amount":4000, "snapshot":choice["snapshot"]}
    before = call("dashboard")
    assert call(first+"/match", payload)["remaining"] == 6000
    call(first+"/match", payload, 409)
    call(first+"/matches", status=409)
    assert call("dashboard")["available_cash"] == before["available_cash"] == 46000
    assert call("budget-variance")["outstanding"] == call("forecast")["total_outflow"] == 6000
    assert call("budget-variance")["spent"] == 4000
    assert len(call("transactions")) == 1
    second = _manual(call, post, 6000)
    preview, = call(second+"/matches")["choices"]
    assert preview["prior"] == 4000 and not preview["partial"]
    assert call(second+"/match", dict(payload, confirmed_amount=6000, snapshot=preview["snapshot"]))["status"] == "paid"
    assert call("budget-variance")["spent"] == 10000
    assert call("forecast")["total_outflow"] == 0
    assert call("dashboard")["available_cash"] == 40000
    assert len(call("transactions")) == 2
    call(first+"/reverse", {"reason":"Wrong bill", "confirmed_amount":4000})
    assert call("forecast")["total_outflow"] == 4000
    assert call("dashboard")["available_cash"] == 44000


def test_match_pending_receipt_checks_dates_and_uses_final_payment_date(payment_case):
    call, _, post = payment_case
    invoice = {"source_name":"ABC", "source_type":"invoice", "amount":10000,
               "issued_date":day(-7), "due_date":day(-2), "expected_date":day(-2)}
    item = call("expected-payments", invoice, 201)
    assert not call(_manual(call,post,100,"inflow",-8)+"/matches")["choices"]
    for i, amount in enumerate([3500, 6500]):
        tx = _manual(call, post, amount, "inflow", i-1)
        choice, = call(tx+"/matches")["choices"]
        cash = call("dashboard")["available_cash"]
        call(tx+"/match", {"kind":"expected-payments", "source_id":item["id"], "confirmed_amount":amount,
                           "snapshot":choice["snapshot"]})
        assert call("dashboard")["available_cash"] == cash
        assert call("forecast")["total_inflow"] == (6500 if i == 0 else 0)
        assert call("expected-payments")[0]["received_date"] == (None if i == 0 else day(0))
    assert call("insights")["receipts"]["dated_count"] == 1


def test_match_filters_and_stale_selection(payment_case):
    call, bill, post = payment_case
    target = call("budgets",bill,201)
    call("budgets", dict(bill, status="cancelled"),201)
    call("budgets", dict(bill, status="paid", posting=post()),201)
    call("budgets", dict(bill, status="paid", already_recorded=True),201)
    tx = _manual(call,post,4000)
    assert call(_manual(call,post,11000)+"/matches")["choices"] == []
    choice, = call(tx+"/matches")["choices"]
    assert choice["id"] == target["id"]
    payload = {"kind":"budgets","source_id":target["id"],"confirmed_amount":4000,"snapshot":choice["snapshot"]}
    call(f"budgets/{target['id']}", dict(bill,status="paid",posting=post(2000)), method="PUT")
    call(tx+"/match",payload,409)
    assert call(_manual(call,post,2000,offset=-1)+"/matches")["choices"] == []
    new, = call(tx+"/matches")["choices"]
    assert new["remaining"] == 4000
    call(tx+"/match",dict(payload, snapshot=new["snapshot"]))
    full = _manual(call,post,10000)
    historical, = call(full+"/matches")["choices"]
    assert historical["historical"]
    call(full+"/match", dict(payload, confirmed_amount=10000, source_id=historical["id"], snapshot=historical["snapshot"]))
    assert call("activity")["items"][0]["action"] == "Matched historical transaction"


def test_match_cannot_cross_workspaces_or_use_adjustments(workspace_client):
    from uuid import uuid4
    client, _ = workspace_client
    a, org, _ = register(client, "matcha@example.com", "A")
    b, other, _ = register(client, "matchb@example.com", "B")
    first, second = [f"/api/v1/workspaces/{i}/" for i in (org,other)]
    account = client.post(first+"accounts", headers=a, json={"name":"Bank","account_type":"bank",
        "opening_date":day(-1),"opening_balance":1000}).json()["id"]
    bill = {"name":"Other rent","category":"Rent","planned_amount":500,"due_date":day(0)}
    foreign = client.post(second+"budgets", headers=b, json=bill).json()["id"]
    tx = client.post(first+"transactions", headers=a, json={"account_id":account,"transaction_type":"outflow",
        "category":"Rent","amount":500,"transaction_date":day(0)}).json()["id"]
    url = first+f"transactions/{tx}/match"
    assert client.get(url+"es", headers=a).json()["choices"] == []
    assert client.get(url+"es", headers=b).status_code == 404
    assert client.post(url, headers=a, json={"kind":"budgets","source_id":foreign,"confirmed_amount":500}).status_code == 404
    adjustment = client.post(first+f"accounts/{account}/adjustments", headers=a, json={
        "key":str(uuid4()),"mode":"subtract","expected_balance":500,"amount":100}).json()
    assert client.get(first+f"transactions/{adjustment['transaction_id']}/matches", headers=a).status_code == 409


def test_no_duplicate_bills_or_overlapping_series(payment_case):
    call, bill, _ = payment_case
    first = call("budgets", bill, 201)
    call("budgets", dict(bill, name=" Office   RENT ", category="RENT", planned_amount="10000.00"),409)
    assert len(call("budgets")) == 1
    assert call("forecast")["total_outflow"] == 10000
    second = call("budgets", dict(bill,due_date=day(5)),201)
    call(f"budgets/{second['id']}", bill, 409, "PUT")
    # A collision in the last generated month must roll back the entire batch.
    call("budgets", dict(bill,due_date="2030-03-31"),201)
    call("budgets",dict(bill,is_recurring=True,months=3,due_date="2030-01-31"),409)
    assert len(call("budgets")) == 3
    call(f"budgets/{first['id']}",dict(bill,status="cancelled"),method="PUT")
    call("budgets",bill,201)
    call(f"budgets/{first['id']}",bill,409,"PUT")


def test_search_explains_ineligible_records_and_refreshes_new_bills(payment_case):
    call, bill, post = payment_case
    small = call("budgets",dict(bill, planned_amount=2000),201)
    paid = call("budgets",dict(bill, name="Old invoice",status="paid",posting=post()),201)
    tx = _manual(call,post,3000)
    result = call(tx+"/matches")
    assert not result["choices"]
    reasons = {i["id"]:i["reason"] for i in result["unavailable"]}
    assert "exceeds" in reasons[small["id"]] and "linked" in reasons[paid["id"]]
    new = call("budgets",bill,201)
    result = call(tx+"/matches")
    assert [r["id"] for r in result["choices"]] == [new["id"]]
    assert all("snapshot" not in row for row in result["unavailable"])
    call(tx+"/match",{"kind":"budgets","source_id":small["id"],"confirmed_amount":3000,
                      "snapshot":result["choices"][0]["snapshot"]},409)


def test_monthly_parking_overrun_preserves_plan_cash_and_later_months(payment_case):
    from calendar import monthrange
    call, _, post = payment_case
    today = business_today()
    due = today.replace(day=monthrange(today.year, today.month)[1])
    bill = call("budgets", {"name":"Parking", "category":"Parking", "planned_amount":3000,
        "due_date":str(due), "is_recurring":True, "months":2}, 201)
    expense = call("transactions", {"account_id":post()["account_id"], "transaction_type":"outflow",
        "category":"parking", "amount":5000, "transaction_date":day(0)}, 201)
    path = f"transactions/{expense['id']}"
    report = call(path+"/matches")
    choice, = report["choices"]
    assert choice["id"] == bill["id"] and choice["over_budget"] == 2000
    assert choice["remaining"] == 0 and not choice["partial"]
    assert "month" in report["unavailable"][0]["reason"]
    confirm = {"kind":"budgets", "source_id":bill["id"], "confirmed_amount":5000, "snapshot":choice["snapshot"]}
    cash = call("dashboard")["available_cash"]
    forecast = call("forecast")["total_outflow"]
    result = call(path+"/match", confirm)
    assert result["status"] == "paid" and result["remaining"] == 0 and result["over_budget"] == 2000
    call(path+"/match", confirm, 409)
    current, following = sorted(call("budgets"), key=lambda row: row["due_date"])
    assert current["planned_amount"] == 3000 and current["settled_amount"] == 5000
    assert current["remaining_amount"] == 0 and following["remaining_amount"] == 3000
    assert call("dashboard")["available_cash"] == cash == 45000
    assert len(call("transactions")) == 1
    assert call("forecast")["total_outflow"] == forecast - 3000
    summary = call("budget-variance")
    assert summary["spent"] == 5000 and summary["budget"] == 3000
    assert summary["variance"] == -2000 and summary["outstanding"] == 0
    call(f"budgets/{bill['id']}/void", {"confirmed_amount":5000})
    assert call("dashboard")["available_cash"] == 50000
    assert call("budget-variance")["spent"] == 0


def test_monthly_overrun_after_partial_and_reversals(payment_case):
    call, bill, post = payment_case
    target = call("budgets", dict(bill, is_recurring=True, due_date=day(0), planned_amount=3000), 201)
    path = f"budgets/{target['id']}"
    call(path, dict(bill, is_recurring=True, due_date=day(0), planned_amount=3000,
                    status="paid", posting=post(1000)), method="PUT")
    first = call("transactions")[0]
    tx = _manual(call, post, 4000)
    choice, = call(tx+"/matches")["choices"]
    assert choice["over_budget"] == 2000 and choice["prior"] == 1000
    call(tx+"/match", {"kind":"budgets", "source_id":target["id"], "confirmed_amount":4000,
                       "snapshot":choice["snapshot"]})
    call(f"transactions/{first['id']}/reverse", {"confirmed_amount":1000, "reason":"Wrong bank"})
    assert call("budgets")[0]["status"] == "paid"
    assert call("budget-variance")["outstanding"] == 0
    assert call("budget-variance")["variance"] == -1000
    assert call(tx+"/reverse", {"confirmed_amount":4000, "reason":"Correction"})["remaining_amount"] == 3000
    assert call("dashboard")["available_cash"] == 50000


def test_overrun_requires_open_monthly_budget_same_category_and_period(payment_case):
    call, bill, post = payment_case
    monthly = dict(bill, planned_amount=3000, is_recurring=True, due_date=day(0))
    wrong = call("budgets", dict(monthly, category="Parking"), 201)
    call("budgets", dict(monthly, due_date=day(-1)), 201)
    call("budgets", dict(monthly, is_recurring=False), 201)
    tx = _manual(call, post, 5000)
    report = call(tx+"/matches")
    assert not report["choices"] and len(report["unavailable"]) == 3
    call(tx+"/match", {"kind":"budgets", "source_id":wrong["id"], "confirmed_amount":5000,
                       "snapshot":"0"*64}, 409)
    call("expected-payments", {"source_name":"ABC", "source_type":"invoice", "amount":3000,
          "due_date":day(0), "expected_date":day(0)}, 201)
    assert not call(_manual(call,post,5000,"inflow")+"/matches")["choices"]
