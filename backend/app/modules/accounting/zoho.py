"""On-demand, read-only Zoho Books India adapter. No raw provider data in requests."""
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from io import StringIO
import json
import re
from time import monotonic

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.core.config import settings
from app.core.dates import business_today
from app.modules.finance.models import FinancialAccount
from app.modules.organizations.models import MembershipRole
from .statements import Statement, Confirmation, reconcile

URL = "https://www.zohoapis.in/books/v3/banktransactions"
INFLOWS = {"sales_without_invoices", "expense_refund", "owner_contribution",
           "interest_income", "other_income", "deposit"}
OUTFLOWS = {"owner_drawings", "expense"}
ID = re.compile(r"[0-9]{1,35}")


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: int = Field(gt=0)
    start: date
    end: date


class Approval(Period):
    preview: str = Field(min_length=64, max_length=64)
    decisions: dict[int, int] = Field(default_factory=dict, max_length=1000)
    closing: str | None = Field(default=None, pattern=r"^-?[0-9]{1,15}(\.[0-9]{1,4})?$")


def connection(member):
    if (member.role == MembershipRole.OWNER and member.organization_id == settings.ZOHO_WORKSPACE_ID
            and settings.ZOHO_ACCOUNT_ID and ID.fullmatch(settings.ZOHO_ORGANIZATION_ID)
            and ID.fullmatch(settings.ZOHO_BANK_ID) and settings.ZOHO_ACCESS_TOKEN
            and settings.ZOHO_ACCESS_TOKEN.get_secret_value().strip()):
        return settings.ZOHO_ACCOUNT_ID
    return None


def movement(row, period):
    if not isinstance(row, dict) or str(row.get("account_id")) != settings.ZOHO_BANK_ID:
        raise ValueError
    if row.get("status") == "excluded":
        return None
    if row.get("account_type") not in {"bank", "cash"} or row.get("currency_code") != "INR":
        raise HTTPException(422, "Only INR bank and cash accounts are supported.")
    kind = row.get("transaction_type")
    if (kind not in INFLOWS | OUTFLOWS or
            row.get("status") not in {"categorized", "matched", "manually_added"}):
        raise HTTPException(422, "This range includes unsupported or uncategorised entries. Narrow the dates or use CSV.")
    # For a Zoho bank/cash asset a deposit debits the ledger. This differs
    # from a debit column on a customer bank statement.
    direction = "debit" if kind in INFLOWS else "credit"
    if row.get("debit_or_credit") != direction:
        raise HTTPException(422, "An entry has an unexpected cash direction. Check Zoho or import a CSV.")
    key = str(row["transaction_id"])
    day = date.fromisoformat(row["date"])
    value = Decimal(str(row["amount"]))
    if (not ID.fullmatch(key) or not period.start <= day <= period.end or
            not value.is_finite() or not 0 < value < 10**15 or value.as_tuple().exponent < -4):
        raise ValueError
    ref = f"Zoho:{settings.ZOHO_ORGANIZATION_ID}:{settings.ZOHO_BANK_ID}:{key}"
    amount = value if direction == "debit" else -value
    return ref, day, format(amount, "f"), kind.replace("_", " ").capitalize(), row.get("description") or row.get("payee") or ""


def fetch(period):
    headers = {"Authorization": "Zoho-oauthtoken " + settings.ZOHO_ACCESS_TOKEN.get_secret_value().strip()}
    params = dict(organization_id=settings.ZOHO_ORGANIZATION_ID, account_id=settings.ZOHO_BANK_ID,
                  date_start=str(period.start), date_end=str(period.end), sort_column="date", per_page=200)
    deadline = monotonic() + 21
    rows = []
    try:
        with httpx.Client(trust_env=False, follow_redirects=False) as client:
            for page in range(1, 7):
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise HTTPException(504, "Zoho took too long. Try a shorter period.")
                response = client.get(URL, params={**params, "page": page}, headers=headers, timeout=min(remaining, 6))
                if response.status_code in (401, 403):
                    raise HTTPException(503, "Zoho access failed. Ask the server operator to renew read access.")
                if response.status_code == 429:
                    raise HTTPException(429, "Zoho request limit reached. Wait and preview again.")
                response.raise_for_status()
                data = json.loads(response.content, parse_float=Decimal)
                if not isinstance(data, dict) or data.get("code") != 0 or not isinstance(data.get("banktransactions"), list):
                    raise ValueError
                batch = data["banktransactions"]
                if len(batch) > 200 or (page > 5 and batch):
                    raise HTTPException(422, "Too many transactions. Select a shorter period.")
                for item in batch:
                    row = movement(item, period)
                    if row:
                        rows.append(row)
                more = data.get("page_context", {}).get("has_more_page", len(batch) == 200)
                if not isinstance(more, bool) or (more and not batch):
                    raise ValueError
                if not more:
                    break
    except (httpx.HTTPError, InvalidOperation, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(502, "Could not verify the complete Zoho response. No entries saved.") from None
    if not rows:
        raise HTTPException(422, "No eligible Zoho entries in this period.")
    stream = StringIO()
    writer = csv.writer(stream)
    writer.writerow(["Reference", "Date", "Amount", "Category", "Description"])
    writer.writerows(sorted(rows, key=lambda r: (r[1], r[0])))
    if stream.tell() > 1_000_000:
        raise HTTPException(422, "Choose a shorter period.")
    return stream.getvalue()


def review(db, member, period):
    if period.account_id != connection(member):
        raise HTTPException(403, "No Zoho connection available for this account.")
    account = db.scalar(select(FinancialAccount).where(
        FinancialAccount.organization_id == member.organization_id,
        FinancialAccount.id == period.account_id, FinancialAccount.is_active.is_(True)))
    if not account:
        raise HTTPException(404, "Active account not found.")
    if not account.opening_date <= period.start <= period.end <= business_today() or (period.end-period.start).days > 30:
        raise HTTPException(422, "Choose up to 31 days within the account history, through today.")
    # Fetch again on confirmation. Only the server can label entries as Zoho.
    content = fetch(period)
    args = dict(account_id=period.account_id, csv_text=content, layout="signed")
    if isinstance(period, Approval):
        payload = Confirmation(**args, preview=period.preview, decisions=period.decisions, closing=period.closing)
    else:
        payload = Statement(**args)
    return reconcile(db, member, payload, source="zoho")
