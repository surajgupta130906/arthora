"""Scheduled checks use fictional workspaces and never post to the ledger."""
from datetime import datetime, timedelta
import json

from fastapi import HTTPException
import pytest
from sqlalchemy import select

from app.modules.accounting import monitor, zoho
from app.modules.accounting.models import ZohoSchedule
from app.modules.organizations.models import Membership, MembershipRole, Organization
from run_zoho_checks import run_due
from .test_accounting import day
from .test_workspaces import workspace_client, register
from .test_zoho_connections import configure, route


@pytest.fixture
def setup(workspace_client, monkeypatch):
    client, factory = workspace_client
    owner, org, uid = register(client, "owner@example.com", "Owner")
    base = f"/api/v1/workspaces/{org}/"
    aid = client.post(base+"accounts", headers=owner, json=dict(name="Test", account_type="bank",
        opening_date=day(-5),opening_balance=500)).json()["id"]
    configure(monkeypatch, [route(aid, org, access_token="private-token")])
    clock = [datetime(2026,12,31,5)]
    monkeypatch.setattr(monitor, "utc_now", lambda: clock[0])
    calls = []

    def fake(period, destination, *, allow_empty=False):
        calls.append((period, destination))
        return f"Reference,Date,Amount,Description\nREF01,{day()},500,Private description"
    monkeypatch.setattr(zoho, "fetch", fake)
    url = base+"statements/zoho/monitor/"+str(aid)

    def api(method="GET", body=None, expected=200, headers=owner):
        result = client.request(method, url+("/check" if method=="POST" else ""), json=body, headers=headers)
        assert result.status_code == expected, result.text
        return result.json()

    return api, factory, clock, calls, org, aid, base, owner, client


def test_opt_in_due_and_confirmation(setup):
    api, factory, clock, calls, org, aid, base, owner, client = setup
    assert api()["hours"] == 0 and run_due(factory) == {}
    api("PUT", dict(hours=2,days=7), 422)
    api("PUT", dict(hours=1,days=90), 422)
    api("PUT", dict(hours=1,days=7,auto_post=True), 422)
    api("PUT", dict(hours=6,days=30))
    assert run_due(factory,org+1) == {} and not calls
    assert run_due(factory,org) == {"ok":1} and run_due(factory) == {}
    state = api()
    last = state["recent"][0]
    assert last["new"] == 1 and last["start"] == day(-5) and last["end"] == day()
    assert state["next_at"] == "2026-12-31T11:00:00Z"
    assert last["at"] == state["last_success"] and not state["running"]
    assert all(text not in json.dumps(state) for text in ("REF01","private-token","Private description"))
    assert client.get(base+"transactions",headers=owner).json() == []
    assert client.get(base+"statements/history",headers=owner).json()["items"] == []
    period = dict(account_id=aid,start=day(-5),end=day())
    path = base+"statements/zoho/"
    preview = client.post(path+"preview",headers=owner,json=period).json()
    assert client.post(path+"confirm",headers=owner,json=dict(period,preview=preview["preview"])).status_code == 200
    clock[0] += timedelta(hours=7)
    assert api()["overdue"] and run_due(factory) == {"ok":1}
    assert api()["recent"][0]["known"] == 1
    assert len(client.get(base+"transactions",headers=owner).json()) == 1
    api("PUT", dict(hours=0, days=7))
    clock[0] += timedelta(days=2)
    assert not run_due(factory) and len(api()["recent"])==2
    api("POST", expected=409)


def test_failure_recovery_and_empty_results(setup, monkeypatch):
    api, factory, clock, *_ = setup
    api("PUT", dict(hours=24,days=7))
    def failure(*args, **kwargs):
        raise HTTPException(429, "sensitive response")
    monkeypatch.setattr(zoho,"fetch",failure)
    assert run_due(factory)=={"rate_limit":1}
    result = api()
    assert "sensitive" not in str(result) and result["failures"]==1 and not result["last_success"]
    assert result["next_at"]=="2026-12-31T05:15:00Z"
    monkeypatch.setattr(zoho,"fetch",lambda *args, **kwargs: None)
    clock[0] += timedelta(minutes=15)
    assert run_due(factory)=={"ok":1}
    assert api()["failures"]==0 and api()["recent"][0]["new"]==0
    for _ in range(5):
        clock[0] += timedelta(hours=1)
        result=api("POST")
    assert len(result["recent"])==5 and result["recent"][0]["source"]=="manual"


def test_lease_and_cancel_during_fetch(setup, monkeypatch):
    api, factory, clock, _, org, aid, *_ = setup
    api("PUT",dict(hours=1,days=7))
    with factory() as db:
        assert monitor.claim(db,aid,False)
    assert api()["running"] and run_due(factory)=={}
    api("POST",expected=409)
    clock[0]+=timedelta(minutes=4)
    def pause(*args,**kwargs):
        assert not run_due(factory)
        api("PUT",dict(hours=0,days=7))
        return None
    monkeypatch.setattr(zoho,"fetch",pause)
    assert run_due(factory)=={"superseded":1}
    assert api()["recent"]==[] and not api()["running"]


@pytest.mark.parametrize("reason",["revoked","remapped","demo"])
def test_access_and_route_changes_pause_checks(setup,monkeypatch,reason):
    api, factory, _, calls, org, aid, base, owner, client=setup
    manager, other, uid=register(client,"manager@example.com","Manager")
    with factory.begin() as db:
        db.add(Membership(user_id=uid,organization_id=org,role=MembershipRole.MANAGER))
    api(headers=manager,expected=403)
    api("PUT",dict(hours=6,days=1),headers=manager,expected=403)
    api("POST",headers=manager,expected=403)
    assert client.get(f"/api/v1/workspaces/{other}/statements/zoho/monitor/{aid}",headers=manager).status_code==403
    api("PUT",dict(hours=6,days=1))
    with factory.begin() as db:
        if reason=="revoked":
            db.scalar(select(Membership).where(Membership.organization_id==org,
                Membership.role==MembershipRole.OWNER)).role=MembershipRole.VIEWER
        elif reason=="demo":
            db.get(Organization,org).is_demo=True
        else:
            configure(monkeypatch,[route(aid,org,bank="999",access_token="new")])
            assert api()["remapped"] and api()["hours"] == 0
    assert run_due(factory)=={"disconnected":1} and not calls
    with factory() as db:
        assert db.get(ZohoSchedule,aid).hours==0


def test_missing_migration_does_not_break_existing_imports(setup):
    api, factory, _, _, org, aid, base, owner, client = setup
    with factory.begin() as db:
        ZohoSchedule.__table__.drop(db.connection())
    assert "migration" in api(expected=503)["detail"]
    assert client.get(base+"statements/zoho/connections",headers=owner).json()["state"]=="configured"


def test_conflicts_and_unlinked_matches_are_only_counted(setup, monkeypatch):
    api, factory, _, _, _, aid, base, owner, client = setup
    path = base + "statements/zoho/"
    period = dict(account_id=aid, start=day(), end=day())
    prev = client.post(path+"preview", headers=owner, json=period).json()
    client.post(path+"confirm", headers=owner, json=dict(period, preview=prev["preview"])).raise_for_status()
    records = client.get(base+"transactions", headers=owner).json()
    def mixed(*args, **kwargs):
        return f"Reference,Date,Amount\nREF01,{day()},510\nOTHER,{day()},500\nNEW,{day()},420"
    monkeypatch.setattr(zoho, "fetch", mixed)
    api("PUT", dict(hours=24, days=7))
    assert run_due(factory) == {"ok": 1}
    result = api()["recent"][0]
    assert result["conflict"] == result["review"] == result["new"] == 1
    assert client.get(base+"transactions", headers=owner).json() == records


def test_migration_on_existing_schema(setup, monkeypatch):
    from pathlib import Path
    import runpy
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import inspect

    api, factory, *_ = setup
    migration = Path(__file__).parents[1] / "alembic/versions/e8a40619cb72_zoho_schedules.py"
    functions = runpy.run_path(str(migration))
    with factory.begin() as db:
        conn = db.connection()
        ZohoSchedule.__table__.drop(conn)
        operations = Operations(MigrationContext.configure(conn))
        monkeypatch.setitem(functions["upgrade"].__globals__, "op", operations)
        functions["upgrade"]()
        assert {c["name"] for c in inspect(conn).get_columns("zoho_schedules")} == set(ZohoSchedule.__table__.columns.keys())
        functions["downgrade"]()
        functions["upgrade"]()
    api("PUT", dict(hours=6, days=7))
    with factory.begin() as db:
        operations = Operations(MigrationContext.configure(db.connection()))
        monkeypatch.setitem(functions["downgrade"].__globals__, "op", operations)
        with pytest.raises(RuntimeError, match="Preserve"):
            functions["downgrade"]()
