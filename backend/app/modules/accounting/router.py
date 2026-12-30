from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.auth.dependencies import workspace_member, writable_workspace
from app.modules.organizations.models import Membership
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
def preview(payload: Statement, member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    return reconcile(db, member, payload)


@router.post("/statements/confirm")
def confirm(payload: Confirmation, member: Membership = Depends(writable_workspace), db: Session = Depends(get_db)):
    return reconcile(db, member, payload)
