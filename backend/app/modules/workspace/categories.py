"""Reusable names scoped to one business and one direction of cash flow."""
from typing import Literal
from unicodedata import normalize

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.auth.dependencies import workspace_member, writable_workspace
from app.modules.budgets.models import BudgetItem
from app.modules.finance.models import Transaction, WorkspaceCategory
from app.modules.organizations.models import Membership

router = APIRouter()
Movement = Literal["inflow", "outflow"]
DEFAULTS = {
    "inflow": ("Sales", "Customer receipt", "Services", "Interest", "Other income"),
    "outflow": ("Inventory", "Rent", "Salaries", "Electricity", "Transport", "Marketing",
                "Utilities", "Taxes", "Loan repayment", "Other"),
}


def clean_name(value: str) -> str:
    return normalize("NFC", " ".join(value.split()))


class CategoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    movement: Movement
    name: str = Field(min_length=1, max_length=100)

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value):
        if isinstance(value, str):
            value = clean_name(value)
            if not value or any(ord(c) < 32 for c in value):
                raise ValueError("Enter a category name")
        return value


def catalog(db: Session, org_id: int, movement: Movement) -> dict[str, str]:
    names = {name.casefold(): name for name in DEFAULTS[movement]}
    # Explicit choices survive a cancelled form or deletion of the last entry.
    # Also include names from earlier versions and CSV imports without rewriting history.
    queries = [
        select(WorkspaceCategory.name).where(
            WorkspaceCategory.organization_id == org_id, WorkspaceCategory.movement == movement
        ).order_by(WorkspaceCategory.id.desc()),
        select(Transaction.category).where(
            Transaction.organization_id == org_id, Transaction.transaction_type == movement, ~Transaction.is_adjustment
        ).distinct().order_by(Transaction.category),
    ]
    if movement == "outflow":
        queries.append(select(BudgetItem.category).where(
            BudgetItem.organization_id == org_id
        ).distinct().order_by(BudgetItem.category))
    for query in queries:
        for name in db.scalars(query):
            label = clean_name(name)
            if label:
                names.setdefault(label.casefold(), label)
    return names


@router.get("/categories")
def get_categories(org_id: int, movement: Movement, member: Membership = Depends(workspace_member),
                   db: Session = Depends(get_db)):
    names = catalog(db, org_id, movement)
    return {"suggested": DEFAULTS[movement], "custom": list(names.values())[len(DEFAULTS[movement]):]}


@router.post("/categories")
def add_category(org_id: int, payload: CategoryInput, member: Membership = Depends(writable_workspace),
                 db: Session = Depends(get_db)):
    key = payload.name.casefold()
    movement = payload.movement
    lookup = select(WorkspaceCategory.name).where(
        WorkspaceCategory.organization_id == org_id, WorkspaceCategory.movement == movement,
        WorkspaceCategory.name_key == key)
    existing = db.scalar(lookup)
    if existing:
        return {"name": existing, "created": False}
    label = catalog(db, org_id, movement).get(key, payload.name)
    if label in DEFAULTS[movement]:
        return {"name": label, "created": False}
    db.add(WorkspaceCategory(organization_id=org_id, movement=movement, name=label, name_key=key))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # A second tab may have saved the same name during this request.
        existing = db.scalar(lookup)
        if existing:
            return {"name": existing, "created": False}
        raise HTTPException(409, "Could not save this category. Please retry.") from exc
    return {"name": label, "created": True}
