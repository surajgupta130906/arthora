from decimal import Decimal

import httpx
import pytest
from sqlalchemy import select
from pydantic import SecretStr

from app.core.config import settings
from app.modules.accounting import zoho
from app.modules.workspace.history import log
from app.modules.organizations.models import Membership, MembershipRole
from .test_workspaces import register, payment_case, workspace_client
from .test_accounting import day, statement


def mapping(aid):
    return dict(name="Current bank", account_id=aid, layout="signed",
                mapping=dict(reference="Code", date="Posting", amount="INR"))


def test_mapping_lifecycle_and_schema(payment_case):
    call, _, post = payment_case
    path = "statements/mappings"
    data = mapping(post()["account_id"])
    call(path, dict(data, layout="split"), 422)
    call(path, dict(data, mapping=dict(data["mapping"], date="INR")), 422)
    call(path, dict(data, csv_text="never save"), 422)
    call(path, data, 201)
    call(path, dict(data, name=" current BANK "), 409)
    saved, = call(path)
    assert saved == dict(data, id=saved["id"])
    text = f"Code,Posting,INR\nABC,{day()},-5.50"
    file = dict(account_id=data["account_id"], csv_text=text, layout="signed", mapping=saved["mapping"])
    assert call("statements/preview", file)["rows"][0]["amount"] == "-5.50"
    renamed = dict(file, csv_text=text.replace("Code", "ID"))
    remap = call("statements/preview", renamed)
    assert remap["errors"] and remap["mapping"]["reference"] == "" and remap["mapping"]["date"] == "Posting"
    call(path+"/"+str(saved["id"]), method="DELETE", status=204)
    assert call(path) == []
    call(path, data, 201)
    assert not call("transactions")


def test_import_receipt_replay_and_balance(payment_case):
    call, _, post = payment_case
    file = statement(post()["account_id"])
    req = dict(file, preview=call("statements/preview", file)["preview"])
    call("statements/confirm", dict(req, closing="50000"), 409)
    path = "statements/history"
    assert call(path)["items"] == []
    call("statements/confirm", dict(req, closing="50420"))
    event, = call(path)["items"]
    assert event["checked"] and Decimal(event["change"]) == 420 and Decimal(event["after"]) == 50420
    detail = path+"/"+str(event["id"])
    rows = call(detail)
    assert all(r["state"] == "unchanged" for r in rows)
    call("transactions/"+str(rows[0]["id"]), method="DELETE", status=204)
    assert call(detail)[0]["state"] == "unavailable"
    assert call(detail)[0]["original"] == rows[0]["current"]
    assert call("statements/history")["items"][0] == event


def test_old_receipts_paging_and_permissions(workspace_client):
    client, factory = workspace_client
    owner, org, uid = register(client, "first@example.com", "One")
    viewer, other, vid = register(client, "second@example.com", "Two")
    base = f"/api/v1/workspaces/{org}/statements/"
    outside = f"/api/v1/workspaces/{other}/statements/"
    with factory.begin() as db:
        m = Membership(user_id=vid,organization_id=org,role=MembershipRole.VIEWER)
        db.add(m)
        for i in range(12):
            log(db, m, "Reconciled statement", dict(account_id=12, layout="split",
                transaction_ids=[i+100], matched_ids=[], skipped=3))
    items = client.get(base+"history", headers=viewer).json()
    assert len(items["items"]) == 10 and items["items"][0]["change"] is None
    assert len(client.get(base+"history?before="+str(items["before"]), headers=owner).json()["items"]) == 2
    assert client.get(outside+"history/1", headers=viewer).status_code == 404
    assert client.get(base+"mappings", headers=viewer).status_code == 403
    assert client.post(base+"mappings", headers=viewer, json=mapping(1)).status_code == 403
    assert client.get(base+"zoho", headers=viewer).status_code == 403
    assert client.get(outside+"history", headers=viewer).json()["items"] == []


@pytest.fixture
def provider(payment_case, monkeypatch):
    call, _, post = payment_case
    aid = post()["account_id"]
    for field, value in dict(ZOHO_WORKSPACE_ID=1, ZOHO_ACCOUNT_ID=aid, ZOHO_BANK_ID="88",
            ZOHO_ORGANIZATION_ID="55", ZOHO_ACCESS_TOKEN=SecretStr("test-only")).items():
        monkeypatch.setattr(settings, field, value)
    rows = [dict(account_id="88", account_type="bank", transaction_id="11", date=day(), amount="500.01",
        currency_code="INR", transaction_type="deposit", debit_or_credit="debit",status="categorized")]
    pages = [dict(code=0,banktransactions=rows)]
    calls = []
    def get(self,url,params,headers,timeout):
        assert url == zoho.URL and headers["Authorization"] == "Zoho-oauthtoken test-only"
        assert params["organization_id"] == "55" and params["account_id"] == "88"
        calls.append(params["page"])
        response = pages[params["page"]-1]
        status = response if isinstance(response,int) else 200
        return httpx.Response(status, json=response, request=httpx.Request("GET", url))
    monkeypatch.setattr(httpx.Client, "get", get)
    return call, dict(account_id=aid, start=day(), end=day()), rows, pages, calls


def test_zoho_review_refetch_pagination_and_cross_source(provider):
    call, body, rows, pages, calls = provider
    assert call("statements/zoho") == {"account_id":body["account_id"]}
    pages[0]["page_context"] = {"has_more_page": True}
    pages.append(dict(code=0, banktransactions=[dict(rows[0], transaction_id="12",
        debit_or_credit="credit", amount=80, transaction_type="expense")]))
    path = "statements/zoho/"
    preview = call(path+"preview", body)
    assert calls == [1,2] and not call("transactions")
    assert [r["amount"] for r in preview["rows"]] == ["500.01", "-80"]
    req = dict(body, preview=preview["preview"])
    rows[0]["amount"] = "700"
    call(path+"confirm", req, 409)
    assert not call("transactions")
    rows[0]["amount"] = "500.01"
    call(path+"confirm", req)
    assert all(r["status"] == "known" for r in call(path+"preview", body)["rows"])
    assert call("statements/history")["items"][0]["source"] == "zoho"
    data = statement(body["account_id"])
    result = call("statements/preview", data)
    assert result["rows"][1]["status"] == "review"
    assert result["matches"][result["rows"][1]["group"]][0]["linked"]
    confirm = dict(data, preview=result["preview"])
    call("statements/confirm", dict(confirm, decisions={"3":-1}))
    assert len(call("transactions")) == 3
    assert call("statements/history")["items"][0]["skipped"] == 1


@pytest.mark.parametrize("problem,code", [(401,503),(429,429),(500,502),
    ({"account_id":"99"},502),({"currency_code":"USD"},422),({"transaction_type":"transfer"},422),
    ({"debit_or_credit":"credit"},422), ({"amount":"-1"},502)])
def test_zoho_fails_closed(provider, problem, code):
    call, body, rows, pages, calls = provider
    if isinstance(problem, int):
        pages[0] = problem
    else:
        rows[0].update(problem)
    result = call("statements/zoho/preview", body, code)
    assert "test-only" not in str(result) and not call("transactions")


def test_zoho_target_and_window_checked_before_request(provider, monkeypatch):
    call, body, _, _, calls = provider
    path = "statements/zoho/preview"
    call(path, dict(body, account_id=42), 403)
    call(path, dict(body, end=day(1)), 422)
    call(path, dict(body, start=day(-35)), 422)
    call(path, dict(body, csv_text="forged"), 422)
    monkeypatch.setattr(settings, "ZOHO_WORKSPACE_ID", 77)
    assert call("statements/zoho") == {"account_id":None}
    call(path, body, 403)
    assert not calls


def test_zoho_rejects_non_owner_and_hidden_foreign_profiles(workspace_client, monkeypatch):
    client, factory = workspace_client
    owner, org, _ = register(client, "admin@example.com", "First")
    manager, other, uid = register(client, "manager@example.com", "Second")
    with factory.begin() as db:
        db.add(Membership(organization_id=org, user_id=uid, role=MembershipRole.MANAGER))
    base = f"/api/v1/workspaces/{org}/"
    outside = f"/api/v1/workspaces/{other}/statements/"
    aid = client.post(base+"accounts", headers=owner, json=dict(name="Bank",account_type="bank",
        opening_date=day(),opening_balance=1)).json()["id"]
    for field, value in dict(ZOHO_WORKSPACE_ID=org, ZOHO_ACCOUNT_ID=aid, ZOHO_BANK_ID="88",
            ZOHO_ORGANIZATION_ID="55", ZOHO_ACCESS_TOKEN=SecretStr("testing")).items():
        monkeypatch.setattr(settings, field, value)
    assert client.get(base+"statements/zoho", headers=owner).json() == {"account_id":aid}
    assert client.get(base+"statements/zoho", headers=manager).json() == {"account_id":None}
    assert client.post(base+"statements/zoho/preview", headers=manager, json=dict(
        account_id=aid,start=day(),end=day())).status_code == 403
    assert client.post(base+"statements/mappings", headers=owner, json=mapping(aid)).status_code == 201
    key = client.get(base+"statements/mappings", headers=owner).json()[0]["id"]
    assert client.get(outside+"mappings", headers=manager).json() == []
    assert client.post(outside+"mappings", headers=manager, json=mapping(aid)).status_code == 404
    assert client.delete(outside+"mappings/"+str(key), headers=manager).status_code == 404


@pytest.mark.parametrize("separator,marker", [(",", ""), (";", "sep=;\r\n"), ("\t", ""), (";", "")])
def test_monthly_kit_preview_without_manual_mapping(payment_case, separator, marker):
    call, _, post = payment_case
    csv = (f"Bank code,Date,Amount,Category,Description\r\n"
           f"QA61-IN,{day()},12500,Sales,Stationery order\r\n"
           f"QA61-OUT,{day()},-2500,Transport,Local delivery\r\n")
    file = statement(post()["account_id"], "\ufeff" + marker + csv.replace(",", separator))
    result = call("statements/preview", file)
    assert not result["errors"] and result["mapping"]["reference"] == "Bank code"
    assert result["sample"][0][0] == "QA61-IN"
    assert [row["amount"] for row in result["rows"]] == ["12500", "-2500"]
    assert not call("transactions")
    # The browser returns the detected columns on confirmation.
    call("statements/confirm", dict(file, preview=result["preview"], mapping=result["mapping"]))
    assert call("dashboard")["available_cash"] == 60000


def test_incomplete_and_duplicate_mapping_keep_sample_and_block_posting(payment_case):
    call, _, post = payment_case
    file = statement(post()["account_id"], f"Code,Date,Amount\nA12,{day()},15")
    r = call("statements/preview", file)
    assert "Unique reference" in r["errors"][0] and r["sample"][0][0] == "A12"
    duplicate = dict(file, mapping=dict(r["mapping"], reference="Amount"))
    result = call("statements/preview", duplicate)
    assert "twice" in result["errors"][0] and result["sample"] == r["sample"]
    assert "preview" not in result
    call("statements/confirm", dict(duplicate, preview="0"*64), 422)
    split = call("statements/preview", dict(file, layout="split"))
    assert "Signed" in split["errors"][-1]
    assert not call("transactions")


def test_explicit_transaction_identifier_precedes_bank_code(payment_case):
    call, _, post = payment_case
    file = statement(post()["account_id"], f'Bank code,UTR,Date,Amount\nABC,UTR123,{day()},"1,000.00"')
    result = call("statements/preview", file)
    assert result["rows"][0]["reference"] == "UTR123"
    assert result["rows"][0]["amount"] == "1000.00"


def test_statement_edits_preserve_file_and_require_fresh_confirmation(payment_case):
    call, _, post = payment_case
    body = statement(post()["account_id"])
    preview = call("statements/preview", body)
    body["edits"] = {"2": {"date": day(-1), "reference": "Bank-123", "category": "New category",
                            "description": "Corrected", "amount": "800.50"}}
    call("statements/confirm", dict(body, preview=preview["preview"]), 409)
    revised = call("statements/preview", body)
    assert not revised["errors"]
    assert revised["source_rows"] == preview["source_rows"]
    assert revised["rows"][1] == preview["rows"][1]
    assert revised["rows"][0]["date"] == day(-1) and revised["rows"][0]["reference"] == "Bank-123"
    assert not call("transactions")
    call("statements/confirm", dict(body, preview=revised["preview"], closing="50720.50"))
    tx = next(x for x in call("transactions") if x["description"] == "Corrected")
    assert tx["transaction_date"] == day(-1) and tx["category"] == "New category"
    assert Decimal(str(tx["amount"])) == Decimal("800.50")
    assert all(row["status"] == "known" for row in call("statements/preview", body)["rows"])
    assert call("statements/preview", dict(body, edits={}))["errors"]
    body["edits"]["3"] = {"reference": "new-id", "amount": "10"}
    assert "already recorded" in call("statements/preview", body)["errors"][0]


def test_per_row_values_can_fill_missing_columns_and_fix_invalid_cells(payment_case):
    call, _, post = payment_case
    data = statement(post()["account_id"], "Date,Amount\ninvalid,NaN\ninvalid,-45")
    result = call("statements/preview", data)
    assert len(result["source_rows"]) == 2 and result["errors"]
    data["edits"] = {"2": dict(reference="A", date=day(), amount="150", category="Sales"),
                     "3": dict(reference="B", date=day(), category="Parking")}
    result = call("statements/preview", data)
    assert not result["errors"] and len(result["rows"]) == 2
    call("statements/confirm", dict(data, preview=result["preview"], closing="50105"))


def test_edited_split_columns_still_validate_direction_date_and_reference(payment_case):
    call, _, post = payment_case
    data = dict(account_id=post()["account_id"], layout="split",
                csv_text=f"Reference,Date,Debit,Credit\nR1,{day()},100,\nR2,{day()},,150")
    for change in ({"credit":"25"}, {"date":day(1)}, {"date":day(-31)}, {"reference":" r2 "},
                   {"reference":""}, {"debit":"0"}, {"category":"x"*101}):
        invalid = dict(data, edits={"2":change})
        assert call("statements/preview", invalid)["errors"]
        call("statements/confirm", dict(invalid, preview="0"*64), 422)
    call("statements/preview", dict(data, edits={"2":{"account_id":"42"}}), 422)
    assert call("statements/preview", dict(data, edits={"87":{"debit":"2"}}))["errors"]
    data["edits"] = {"2":{"credit":"40.01","debit":""}}
    preview = call("statements/preview", data)
    assert preview["rows"][0]["amount"] == "40.01"
    assert not call("transactions")


def test_date_edit_recovers_signed_file_after_split_selection(payment_case):
    call, _, post = payment_case
    path = "statements/preview?detect_layout=true"
    file = dict(account_id=post()["account_id"], layout="split",
                csv_text=f"Bank code,Date,Amount,Category,Description\nQA61-IN,{day()},12500,Sales,Order\nQA61-OUT,{day()},-2500,Transport,Delivery")
    for mapping in [{}, {"reference":"Bank code", "date":"Date", "debit":"Debit", "credit":"Credit"}]:
        initial = call(path, dict(file, mapping=mapping))
        assert initial["layout"] == "signed" and not initial["errors"]
        assert initial["mapping"]["amount"] == "Amount" and "debit" not in initial["mapping"]
    edited = dict(file, layout=initial["layout"], mapping=initial["mapping"],
                  edits={"2":{"date":day(-5)}, "3":{"date":day(-3)}})
    result = call("statements/preview", edited)
    assert not result["errors"] and [x["date"] for x in result["rows"]] == [day(-5), day(-3)]
    assert [x["amount"] for x in result["rows"]] == ["12500","-2500"]
    assert not call("transactions")
    call("statements/confirm", dict(edited, preview=result["preview"], closing="60000"))
    assert call("statements/history")["items"][0]["layout"] == "signed"


def test_date_preview_split_file_and_custom_sides(payment_case):
    call, _, post = payment_case
    file = statement(post()["account_id"], f"Reference,Date,Debit,Credit\nA,{day()},,500\nB,{day()},100,")
    path = "statements/preview?detect_layout=true"
    result = call(path, file)
    assert result["layout"] == "split" and not result["errors"]
    file.update(layout="split", edits={"2":{"credit":"500","date":day(-1)}, "3":{"debit":"100","date":day(-2)}},
                mapping={"reference":"Reference","date":"Date","debit":"","credit":""})
    result = call("statements/preview", file)
    assert not result["errors"] and [x["amount"] for x in result["rows"]] == ["500", "-100"]
    for debit in ("", "100"):
        file["edits"]["2"]["debit"] = debit
        file["edits"]["2"]["credit"] = "500" if debit else ""
        result = call("statements/preview", file)
        assert result["errors"] and "preview" not in result
        call("statements/confirm",dict(file,preview="0"*64),422)
    assert not call("transactions")


def test_auto_detection_respects_mixed_headers_and_custom_mapping(payment_case):
    call, _, post = payment_case
    path = "statements/preview?detect_layout=true"
    file = statement(post()["account_id"], f"Reference,Date,Amount,Debit,Credit\nA,{day()},-100,100,")
    assert call(path,file)["layout"] == "signed"
    assert call(path,dict(file, layout="split"))["layout"] == "split"
    file.update(csv_text=f"Reference,Date,Amount,Out,In\nA,{day()},200,100,",
                layout="split",mapping=dict(reference="Reference",date="Date",debit="Out",credit="In"))
    result = call(path,file)
    assert result["layout"] == "split" and result["rows"][0]["amount"] == "-100"


def test_restore_or_exclude_conflict_requires_new_preview(payment_case):
    call, _, post = payment_case
    body = statement(post()["account_id"])
    preview, confirm = "statements/preview", "statements/confirm"
    call(confirm, dict(body, preview=call(preview, body)["preview"]))
    more = dict(body, csv_text=body["csv_text"] + f"\nR3,{day()},125,Sales,New")
    changed = dict(more, edits={"2": {"reference": "Replacement"}, "3": {"amount": "-90"}})
    blocked = call(preview, changed)
    first, second, new = blocked["rows"]
    assert first["conflict"] == "reference" and first["original_reference"] == "R1"
    assert second["conflict"] == "changed" and Decimal(second["recorded"]["amount"]) == -80
    assert new["status"] == "new" and len(blocked["errors"]) == 2
    call(confirm, dict(changed, preview=blocked["preview"]), 409)
    assert call(preview, more)["rows"][0]["status"] == "known"
    call(preview, dict(changed, exclude_conflicts=[4]), 409)
    call(preview, dict(changed, exclude_conflicts=[88]), 409)
    partial = dict(changed, exclude_conflicts=[2, 3])
    call(confirm, dict(partial, preview=blocked["preview"]), 409)
    ready = call(preview, partial)
    assert not ready["errors"] and [r["status"] for r in ready["rows"]] == ["excluded", "excluded", "new"]
    request = dict(partial, preview=ready["preview"])
    call(confirm, dict(request, closing="50555"), 409)
    assert len(call("transactions")) == 2
    assert call(confirm, dict(request, closing="50545")) == {"created": 1, "matched": 0, "skipped": 2}
    receipt = call("statements/history")["items"][0]
    assert receipt["excluded"] == [{"line": 2, "reason": "reference"}, {"line": 3, "reason": "changed"}]
    assert receipt["corrected"] == 0 and Decimal(receipt["change"]) == 125
    assert len(call("transactions")) == 3
    call(confirm, request, 409)
    assert call(preview, changed)["errors"]  # Exclusion is local to this import.
    assert all(r["status"] == "known" for r in call(preview, more)["rows"])


def test_conflicts_recheck_ledger_and_cannot_hide_invalid_rows(payment_case):
    call, _, post = payment_case
    file = statement(post()["account_id"])
    preview, confirm = "statements/preview", "statements/confirm"
    call(confirm, dict(file, preview=call(preview, file)["preview"]))
    bad = dict(file, edits={"2": {"amount": "0"}}, exclude_conflicts=[2])
    assert "nonzero" in call(preview, bad)["errors"][0]
    call(confirm, dict(bad, preview="a"*64), 422)
    change = dict(file, edits={"2": {"date": day(-2)}}, exclude_conflicts=[2])
    ready = call(preview, change)
    recorded = ready["rows"][0]["recorded"]
    assert recorded["date"] == day()
    call(confirm, dict(change, preview=ready["preview"]), 409)  # Nothing new.
    call("transactions/"+str(recorded["id"]), method="DELETE", status=204)
    call(confirm, dict(change, preview=ready["preview"]), 409)
    row = call(preview, file)["rows"][0]
    assert row["conflict"] == "unavailable" and row["recorded"] is None
    assert len(call("statements/history")["items"]) == 1


def test_history_filters_across_pages_and_legacy_receipts(workspace_client):
    client, factory = workspace_client
    owner, org, uid = register(client, "author@example.com", "One")
    outside, other, _ = register(client, "other@example.com", "Two")
    with factory.begin() as db:
        member = db.scalar(select(Membership).filter_by(organization_id=org))
        for i in range(14):
            details = dict(account_id=12, account="Bank 10%" if i != 13 else "Cash",
                           layout="signed" if i == 13 else "split", transaction_ids=[i+1],
                           matched_ids=[], skipped=0)
            if i == 12:
                details["source"] = "zoho"
            log(db, member, "Reconciled statement", details)

    def history(workspace=org, headers=owner, **params):
        result = client.get(f"/api/v1/workspaces/{workspace}/statements/history", params=params, headers=headers)
        assert result.status_code == 200
        return result.json()

    page = history(q="ANK 10%", source="split", order="oldest")
    ids = [event["id"] for event in page["items"]]
    tail = history(q="bank", source="split", order="oldest", before=page["before"])
    assert ids == sorted(ids) and len(ids) == 10 and tail["items"][0]["id"] > ids[-1]
    assert len(tail["items"]) == 2 and tail["before"] is None
    assert history(q="#"+str(ids[0]))["items"] == page["items"][:1]
    assert history(q=page["items"][0]["who"])["items"]
    assert history(q="10_")["items"] == []
    assert len(history(source="zoho")["items"]) == len(history(source="signed")["items"]) == 1
    assert history(workspace=other, headers=outside, q=str(ids[0]))["items"] == []
