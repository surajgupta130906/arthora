"""Exercise the India connector offline using dummy accounts and provider responses."""
import json

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import settings
from app.modules.accounting import zoho, zoho_access
from app.modules.organizations.models import Membership, MembershipRole
from .test_workspaces import register, workspace_client, payment_case
from .test_accounting import day

PATH = "statements/zoho/"


def configure(monkeypatch, routes):
    monkeypatch.setattr(settings, "ZOHO_CONNECTIONS", SecretStr(json.dumps(routes)))


def route(aid, org=1, bank="77", **auth):
    return dict(workspace_id=org, account_id=aid, organization_id="12345", bank_id=bank, **auth)


@pytest.fixture
def renewal(payment_case, monkeypatch):
    call, _, post = payment_case
    aid = post()["account_id"]
    zoho_access._slot.cache_clear()
    monkeypatch.setattr(settings, "ZOHO_CLIENT_ID", SecretStr("testing-client"))
    monkeypatch.setattr(settings, "ZOHO_CLIENT_SECRET", SecretStr("testing-secret"))
    configure(monkeypatch, [route(aid, refresh_token="testing-refresh")])
    renewals, reads = [], []
    responses = [200]
    tokens = [{"access_token":"access-1", "expires_in":3600}, {"access_token":"access-2", "expires_in":3600}]

    def renew(self, url, data, timeout):
        assert url == zoho_access.TOKEN_URL and not self.follow_redirects
        assert data == dict(grant_type="refresh_token", client_id="testing-client",
                            client_secret="testing-secret", refresh_token="testing-refresh")
        renewals.append(1)
        payload = tokens.pop(0)
        return httpx.Response(payload if isinstance(payload, int) else 200, json=payload)

    def read(self, url, params, headers, timeout):
        assert url == zoho.URL and params["organization_id"] == "12345"
        assert params["account_id"] == "77" and not self.follow_redirects
        reads.append(headers["Authorization"])
        data = dict(code=0, banktransactions=[dict(account_id="77", account_type="bank", currency_code="INR",
            amount="425",transaction_id="67",transaction_type="deposit",date=day(),
            status="categorized",debit_or_credit="debit")])
        return httpx.Response(responses.pop(0) if responses else 200, json=data, request=httpx.Request("GET",url))

    monkeypatch.setattr(httpx.Client, "post", renew)
    monkeypatch.setattr(httpx.Client, "get", read)
    yield call, dict(account_id=aid,start=day(),end=day()), renewals, reads, responses, tokens
    zoho_access._slot.cache_clear()


def test_refresh_retry_and_reconcile_once(renewal):
    call, body, renewals, reads, responses, _ = renewal
    assert call(PATH+"connections") == {"state":"configured",
        "accounts":[{"account_id":body["account_id"], "automatic_renewal":True}]}
    assert not renewals and not reads
    preview = call(PATH+"preview", body)
    assert "testing-" not in str(preview) and "access-1" not in str(preview)
    assert not call("transactions")
    responses.extend([401, 200])
    result = call(PATH+"confirm", dict(body, preview=preview["preview"], closing="50425"))
    assert result == {"created":1, "skipped":0, "matched":0}
    assert call(PATH+"preview", body)["rows"][0]["status"] == "known"
    assert len(renewals) == 2 and reads == ["Zoho-oauthtoken access-1"]*2 + ["Zoho-oauthtoken access-2"]*2
    receipt = call("statements/history")["items"][0]
    assert receipt["source"] == "zoho" and "access-2" not in str(receipt)


def test_refresh_on_expiry(renewal, monkeypatch):
    call, body, renewals, reads, _, _ = renewal
    clock = [100]
    for module in (zoho, zoho_access):
        monkeypatch.setattr(module, "monotonic", lambda: clock[0])
    call(PATH+"preview", body)
    clock[0] += 3550
    call(PATH+"preview", body)
    assert len(renewals) == 2 and reads[-1].endswith("access-2")


@pytest.mark.parametrize("response, status", [
    (429,429), (302,503), ({"error":"testing-secret"},503), ({"access_token":"bad token","expires_in":100},503)])
def test_renewal_errors_redacted_and_throttled(renewal, response, status):
    call, body, renewals, reads, _, tokens = renewal
    tokens[0] = response
    assert "testing-" not in str(call(PATH+"preview", body, status))
    call(PATH+"preview", body, 503)
    assert not reads and len(renewals) == 1 and not call("transactions")


def test_no_renewal_loop_or_partial_posting(renewal):
    call, body, renewals, reads, responses, _ = renewal
    preview = call(PATH+"preview", body)
    responses.extend([401,401])
    call(PATH+"confirm", dict(body,preview=preview["preview"]),503)
    assert len(renewals) == 2 and len(reads) == 3
    assert not call("transactions") and not call("statements/history")["items"]


def test_routes_scoped_by_membership_and_active_account(workspace_client, monkeypatch):
    client, factory = workspace_client
    def setup(name):
        headers, org, uid = register(client, name+"@example.com", name)
        url = f"/api/v1/workspaces/{org}/"
        ids = [client.post(url+"accounts", headers=headers, json=dict(name=label, account_type="bank",
            opening_date=day(),opening_balance=1)).json()["id"] for label in ("A bank", "B bank")]
        return headers, org, uid, url+PATH, ids
    owner, first, _, url, (a,b) = setup("one")
    outside, second, uid, other, (c,d) = setup("two")
    with factory.begin() as db:
        db.add(Membership(organization_id=first,user_id=uid,role=MembershipRole.MANAGER))
    configure(monkeypatch, [route(a,first,"11",access_token="one"),route(b,first,"22",access_token="two"),
                            route(c,second,"33",access_token="three"),route(d,first,"44",access_token="misrouted")])
    def account_list(base, headers):
        return client.get(base+"connections",headers=headers).json()
    assert account_list(url,owner) == {"state":"configured","accounts":[
        {"account_id":aid,"automatic_renewal":False} for aid in (a,b)]}
    assert account_list(other,outside)["accounts"] == [{"account_id":c,"automatic_renewal":False}]
    assert account_list(url,outside) == {"state":"owner_only","accounts":[]}
    for aid, code in [(c,403),(d,404)]:
        assert client.post(url+"preview",headers=owner,json=dict(account_id=aid,start=day(),end=day())).status_code == code
    assert client.get(url+"connections",headers={}).status_code in (401,403)
    configure(monkeypatch, [route(d,first,"44",access_token="misrouted")])
    assert account_list(url,owner) == {"state":"inactive","accounts":[]}
    assert client.get(url.rstrip("/"), headers=owner).json() == {"account_id":None}


def test_bad_routes_never_fall_back_to_legacy_token(renewal, monkeypatch):
    call, body, renewals, reads, _, _ = renewal
    aid = body["account_id"]
    legacy = route(aid, access_token="test-only")
    for name, value in legacy.items():
        monkeypatch.setattr(settings, "ZOHO_"+name.upper(), SecretStr(value) if name=="access_token" else value)
    for routes in [[legacy,dict(legacy,bank_id="99")], [legacy,dict(legacy,account_id=aid+1)],
                   [dict(legacy,refresh_token="other")], [dict(legacy,organization_id="bad")], "wrong"]:
        configure(monkeypatch, routes)
        assert call(PATH+"connections") == {"state":"invalid","accounts":[]}
        call(PATH+"preview", body, 403)
    assert not renewals and not reads
