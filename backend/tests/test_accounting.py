from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.core.dates import business_today
from app.modules.organizations.models import Membership, MembershipRole
from .test_workspaces import register, workspace_client, payment_case


def day(offset=0):
    return str(business_today() + timedelta(days=offset))


def statement(account, text=None):
    return dict(account_id=account, layout="signed", csv_text=text or
        f"Reference,Date,Amount,Category,Description\nR1,{day()},500,Sales,ABC\nR2,{day()},-80,Travel,Bus")


def test_preview_atomic_confirm_replay_and_cash_tie(payment_case):
    call, _, post = payment_case
    file = statement(post()["account_id"])
    report = f"reports/cash?start={day()}&end={day()}"
    preview = call("statements/preview", file)
    assert not call("transactions")
    assert not preview["errors"]
    request = dict(file, preview=preview["preview"])
    assert call("statements/confirm", request) == {"created": 2, "matched": 0, "skipped": 0}
    call("statements/confirm", request, 409)
    assert [r["status"] for r in call("statements/preview", file)["rows"]] == ["known", "known"]
    assert call("activity")["items"][0]["action"] == "Reconciled statement"
    result = call(report)
    assert Decimal(result["totals"]["closing"]) == call("dashboard")["available_cash"] == 50420
    assert len(result["entries"]) == 2
    assert result["categories"][0]["category"] == "Travel"
    changed = dict(file, csv_text=file["csv_text"].replace("500", "501"))
    assert call("statements/preview", changed)["errors"]
    call("transactions/" + str(call("transactions")[0]["id"]), status=204, method="DELETE")
    assert call("statements/preview", file)["errors"]


def test_manual_columns_indian_grouping_and_reconcile_existing(payment_case):
    call, bill, post = payment_case
    aid = post()["account_id"]
    call("budgets", dict(bill, status="paid", posting=post(4000)), 201)
    date = business_today().strftime("%d/%m/%Y")
    file = dict(account_id=aid, layout="split", csv_text=f'Code,When,Out,In\nR1,{date},4000,\nR2,{date},0,"1,23,000.70"')
    assert call("statements/preview", file)["columns"] == ["Code","When","Out","In"]
    file["mapping"] = dict(reference="Code",date="When",debit="Out",credit="In")
    preview = call("statements/preview", file)
    first, second = preview["rows"]
    assert first["status"] == "review" and Decimal(second["amount"]) == Decimal("123000.70")
    request = dict(file, preview=preview["preview"])
    call("statements/confirm", request, 422)
    call("statements/confirm", dict(request, decisions={"2":9999}), 409)
    assert len(call("transactions")) == 1
    tx = call("transactions")[0]
    assert call("statements/confirm", dict(request, decisions={"2":tx["id"]}))["matched"] == 1
    assert len(call("transactions")) == 2
    assert float(call("dashboard")["available_cash"]) == 169000.70
    assert Decimal(call("reports/outstanding")["items"][0]["amount"]) == 6000
    assert all(x["status"] == "known" for x in call("statements/preview", file)["rows"])


def test_late_edits_and_duplicate_matches_block_whole_batch(payment_case):
    call, _, post = payment_case
    aid = post()["account_id"]
    file = statement(aid)
    request = dict(file,preview=call("statements/preview",file)["preview"])
    tx = call("transactions", dict(account_id=aid, transaction_type="inflow", transaction_date=day(),
              category="Other", amount=500), 201)
    call("statements/confirm", request, 409)
    file["csv_text"] += f"\nR3,{day()},500,Sales,XYZ"
    request = dict(file,preview=call("statements/preview",file)["preview"])
    call("statements/confirm",dict(request, decisions={"2":tx["id"],"4":tx["id"]}), 409)
    assert len(call("transactions")) == 1
    call("statements/confirm",dict(request, decisions={"2":tx["id"],"4":0}))
    assert len(call("transactions")) == 3


@pytest.mark.parametrize("bad", [f"r1,{day()},300,X,Y", f"X,{day(1)},20,X,Y", f"X,{day(-40)},10,X,Y",
    f"X,{day()},NaN,X,Y",f"X,{day()},0,X,Y",f'X,{day()},"5,5",X,Y',f'X,{day()},-10,X,Y,Z'])
def test_bad_rows_never_import(payment_case,bad):
    call, _, post = payment_case
    file = statement(post()["account_id"])
    file["csv_text"] += "\n"+bad
    assert call("statements/preview",file)["errors"]
    call("statements/confirm",dict(file,preview="0"*64),422)
    assert not call("transactions")


def test_reports_scoped_roles_and_references(workspace_client):
    client, factory = workspace_client
    owner, org, _ = register(client,"a@example.com","A")
    other, org2, user = register(client,"b@example.com","B")
    base = f"/api/v1/workspaces/{org}/"
    outside = f"/api/v1/workspaces/{org2}/"
    cash = f"reports/cash?start={day()}&end={day()}"
    a = client.post(base+"accounts",headers=owner,json=dict(name="One",opening_date=day(),opening_balance=1,account_type="cash")).json()
    assert client.get(base+cash,headers=other).status_code == 404
    assert client.get(outside+cash+"&account_id="+str(a["id"]),headers=other).status_code == 404
    assert client.post(outside+"statements/preview",headers=other,json=statement(a["id"])).status_code == 404
    with factory() as db:
        db.add(Membership(user_id=user,organization_id=org,role=MembershipRole.VIEWER))
        db.commit()
    assert client.get(base+cash,headers=other).status_code == 200
    assert client.post(base+"statements/preview",headers=other,json=statement(a["id"])).status_code == 403
    assert client.post(base+"statements/confirm",headers=other,json=dict(statement(a["id"]), preview="0"*64)).status_code == 403


def test_corrections_void_and_date_boundaries(payment_case):
    call, bill, post = payment_case
    aid = post()["account_id"]
    call("accounts",dict(name="Till", opening_balance=1000, account_type="cash",opening_date=day()),201)
    call("accounts/"+str(aid)+"/adjustments",dict(key=str(uuid4()),mode="add",amount="100",expected_balance=50000),201)
    b = call("budgets",dict(bill,status="paid",posting=post()),201)
    call("budgets/"+str(b["id"])+"/void",{"confirmed_amount":10000})
    call("budgets",dict(bill,name="Supplier",due_date=day(-31)),201)
    call("budgets",dict(bill,status="cancelled"),201)
    assert [i["bucket"] for i in call("reports/outstanding")["items"]] == ["31–60 days"]
    cash = f"reports/cash?start={day(-1)}&end={day()}"
    report = call(cash)
    assert len(report["entries"]) == 1
    assert not report["categories"]
    totals = {k:Decimal(v) for k,v in report["totals"].items()}
    assert totals["closing"] == 51100 and totals["corrections"] == 100 and totals["introduced"] == 1000
    assert Decimal(call(cash+"&account_id="+str(aid))["totals"]["closing"]) == 50100
    call(f"reports/cash?start={day()}&end={day(1)}",status=422)


def test_missing_schema_upgrade_and_history_guard(workspace_client, payment_case):
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from app.modules.accounting.models import StatementLink

    call, _, post = payment_case
    file = statement(post()["account_id"])
    _, factory = workspace_client
    script = Path(__file__).parents[1] / "alembic/versions/d604f8ab72c1_statement_links.py"
    spec = spec_from_file_location("statement_migration", script)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)
    with factory.begin() as db:
        StatementLink.__table__.drop(db.connection())
    assert "d604f8ab72c1" in call("statements/preview", file, 503)["detail"]
    with factory.begin() as db:
        migration.op = Operations(MigrationContext.configure(db.connection()))
        migration.upgrade()
    preview = call("statements/preview", file)
    assert call("statements/confirm", dict(file, preview=preview["preview"]))["created"] == 2
    with factory.begin() as db:
        migration.op = Operations(MigrationContext.configure(db.connection()))
        with pytest.raises(RuntimeError, match="Preserve statement"):
            migration.downgrade()
