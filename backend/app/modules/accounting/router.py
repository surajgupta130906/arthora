from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.auth.dependencies import workspace_member, writable_workspace
from app.modules.organizations.models import Membership
from . import journal, monitor, zoho
from .reports import cash_report, open_items
from .statements import Confirmation, Statement, reconcile

router = APIRouter()


@router.get("/reports/cash")
def cash(org_id: int, start: date, end: date, account_id: int | None = None,
         member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    return cash_report(db, org_id, start, end, account_id)


@router.get("/reports/outstanding")
def outstanding(org_id: int, member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    return open_items(db, org_id)


@router.post("/statements/preview")
def preview(payload: Statement, detect_layout: bool = False,
            member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    return reconcile(db, member, payload, detect_layout=detect_layout)


@router.post("/statements/confirm")
def confirm(payload: Confirmation, member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    return reconcile(db, member, payload)


@router.get("/statements/mappings")
def list_mappings(member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    return list(journal.profiles(db, member.organization_id).values())


@router.post("/statements/mappings", status_code=201)
def store_mapping(payload: journal.Mapping, member: Membership = Depends(writable_workspace),
                  db: Session = Depends(get_db)):
    journal.save_mapping(db, member, payload)
    return {"saved": True}


@router.delete("/statements/mappings/{profile_id}", status_code=204)
def delete_mapping(profile_id: int, member: Membership = Depends(writable_workspace),
                   db: Session = Depends(get_db)):
    journal.remove_mapping(db, member, profile_id)


@router.get("/statements/history")
def import_history(before: int | None = Query(None, gt=0), q: str = Query("", max_length=100),
                   source: Literal["all", "signed", "split", "zoho"] = "all",
                   order: Literal["newest", "oldest"] = "newest",
                   member: Membership = Depends(workspace_member),
                   db: Session = Depends(get_db)):
    return journal.receipts(db, member.organization_id, before, q=q.strip(), source=source, order=order)


@router.get("/statements/history/{event_id}")
def import_detail(event_id: int, member: Membership = Depends(workspace_member), db: Session = Depends(get_db)):
    return journal.receipt_detail(db, member.organization_id, event_id)


@router.get("/statements/zoho")
def zoho_status(member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    # Legacy clients can only use one active destination.
    accounts = zoho.available(db, member)["accounts"]
    return {"account_id": accounts[0]["account_id"] if len(accounts) == 1 else None}


@router.get("/statements/zoho/connections")
def zoho_connections(member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    return zoho.available(db, member)


@router.post("/statements/zoho/preview")
def zoho_preview(payload: zoho.Period, member: Membership = Depends(writable_workspace),
                 db: Session = Depends(get_db)):
    return zoho.review(db, member, payload)


@router.post("/statements/zoho/confirm")
def zoho_confirm(payload: zoho.Approval, member: Membership = Depends(writable_workspace),
                 db: Session = Depends(get_db)):
    return zoho.review(db, member, payload)


@router.get("/statements/zoho/monitor/{account_id}")
def schedule_status(account_id: int, member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    return monitor.status(db, member, account_id)


@router.put("/statements/zoho/monitor/{account_id}")
def schedule_checks(account_id: int, payload: monitor.Preferences,
                    member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    return monitor.configure(db, member, account_id, payload)


@router.post("/statements/zoho/monitor/{account_id}/check")
def check_account(account_id: int, member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    return monitor.check_now(db, member, account_id)
