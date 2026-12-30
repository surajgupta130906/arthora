"""Import preferences and reconciliation receipts from the workspace event log."""
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from app.modules.auth.models import User
from app.modules.budgets.models import WorkspaceEvent
from app.modules.finance.models import FinancialAccount, Transaction
from app.modules.finance.service import active_transactions
from app.modules.workspace.history import commit, log
from .statements import ADAPTERS, entry

SAVED = "Saved statement mapping"
REMOVED = "Removed statement mapping"


class Mapping(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=60)
    account_id: int = Field(gt=0)
    layout: Literal["signed", "split"]
    mapping: dict[str, str] = Field(max_length=6)


def profiles(db, org, lock=False):
    # Reference the original event by ID. Deleting a preset never changes a receipt.
    stmt = select(WorkspaceEvent).where(WorkspaceEvent.organization_id == org,
        WorkspaceEvent.action.in_([SAVED, REMOVED])).order_by(WorkspaceEvent.id)
    active = {}
    for event in db.scalars(stmt.with_for_update() if lock else stmt):
        if event.action == SAVED:
            active[event.id] = dict(event.detail, id=event.id)
        else:
            active.pop(event.detail["profile_id"], None)
    return active


def save_mapping(db, member, data):
    org = member.organization_id
    required = {"date", "reference", *ADAPTERS[data.layout][1]}
    fields = data.mapping
    used = [h for h in fields.values() if h]
    if (set(fields) - required - {"category", "description"} or
            any(not fields.get(k) for k in required) or len(set(used)) != len(used)
            or any(len(h) > 120 for h in used)):
        raise HTTPException(422, "Select a distinct source column for each required field.")
    if not db.scalar(select(FinancialAccount).where(FinancialAccount.organization_id == org,
            FinancialAccount.id == data.account_id, FinancialAccount.is_active.is_(True)).with_for_update()):
        raise HTTPException(404, "Active account not found.")
    current = [p for p in profiles(db, org, lock=True).values() if p["account_id"] == data.account_id]
    if any(p["name"].casefold() == data.name.casefold() for p in current):
        raise HTTPException(409, "This account already has a mapping with that name.")
    if len(current) >= 20:
        raise HTTPException(409, "Remove an old mapping first. Each account can have 20.")
    log(db, member, SAVED, data.model_dump())
    commit(db)


def remove_mapping(db, member, profile_id):
    profile = profiles(db, member.organization_id, lock=True).get(profile_id)
    if not profile:
        raise HTTPException(404, "Mapping not found.")
    log(db, member, REMOVED, {"profile_id": profile_id, "name": profile["name"]})
    commit(db)


def receipts(db, org, before, *, q="", source="all", order="newest"):
    event_id = WorkspaceEvent.id
    detail = WorkspaceEvent.detail
    stmt = select(WorkspaceEvent, User.full_name).join(User, User.id == WorkspaceEvent.user_id).where(
        WorkspaceEvent.organization_id == org, WorkspaceEvent.action == "Reconciled statement")
    if q:
        number = q.removeprefix("#")
        if number.isdecimal() and int(number) < 2**63:
            stmt = stmt.where(event_id == int(number))
        else:
            stmt = stmt.where(or_(User.full_name.icontains(q, autoescape=True),
                                  detail["account"].as_string().icontains(q, autoescape=True)))
    if source != "all":
        # Receipts predating provider support have no source field.
        origin = func.coalesce(detail["source"].as_string(), "csv")
        stmt = stmt.where(origin == ("zoho" if source == "zoho" else "csv"))
        if source != "zoho":
            stmt = stmt.where(detail["layout"].as_string() == source)
    newest = order == "newest"
    if before:
        stmt = stmt.where(event_id < before if newest else event_id > before)
    records = db.execute(stmt.order_by(event_id.desc() if newest else event_id.asc()).limit(11)).all()
    items = []
    for event, who in records[:10]:
        detail = event.detail
        items.append(dict(id=event.id, who=who, when=event.created_at.isoformat()+"Z",
            account_id=detail["account_id"], account=detail.get("account"),
            source=detail.get("source", "csv"), layout=detail["layout"],
            created=len(detail["transaction_ids"]), matched=len(detail["matched_ids"]),
            excluded=detail.get("excluded_rows", []), corrected=len(detail.get("corrected_rows", [])),
            skipped=detail["skipped"], change=detail.get("change"), after=detail.get("after"),
            checked=detail.get("checked", False)))
    return {"items": items, "before": items[-1]["id"] if len(records) > 10 else None}


def receipt_detail(db, org, event_id):
    event = db.scalar(select(WorkspaceEvent).where(WorkspaceEvent.id == event_id,
        WorkspaceEvent.organization_id == org, WorkspaceEvent.action == "Reconciled statement"))
    if not event:
        raise HTTPException(404, "Import not found.")
    d = event.detail
    ids = d["transaction_ids"] + d["matched_ids"]
    created = set(d["transaction_ids"])
    ledger = {t.id: t for t in db.scalars(active_transactions(org).where(Transaction.id.in_(ids)))}
    snapshots = {r["id"]: r for r in d.get("entries", [])}
    result = []
    for key in ids:
        tx, original = ledger.get(key), snapshots.get(key)
        state = "unavailable" if not tx else "current" if not original else "unchanged"
        current = None
        if tx:
            current = entry(tx)
            if tx.account_id != d["account_id"] or (original and original != current):
                state = "changed"
        result.append(dict(id=key, action="Added" if key in created else "Linked",
                           state=state, original=original, current=current))
    return result
