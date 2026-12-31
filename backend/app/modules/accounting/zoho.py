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

from app.core.dates import business_today
from app.modules.finance.models import FinancialAccount
from .zoho_access import access, destinations, timeout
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


def available(db, member):
    state, routes = destinations(member)
    if not routes:
        return {"state": state, "accounts": []}
    ids = db.scalars(select(FinancialAccount.id).where(
        FinancialAccount.organization_id == member.organization_id,
        FinancialAccount.id.in_(routes), FinancialAccount.is_active.is_(True)).order_by(FinancialAccount.id))
    accounts = [{"account_id": key, "automatic_renewal": bool(routes[key].refresh_token)} for key in ids]
    return {"state": state if accounts else "inactive", "accounts": accounts}


def movement(row, period, route):
    if not isinstance(row, dict) or str(row.get("account_id")) != route.bank_id:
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
    ref = f"Zoho:{route.organization_id}:{route.bank_id}:{key}"
    amount = value if direction == "debit" else -value
    return ref, day, format(amount, "f"), kind.replace("_", " ").capitalize(), row.get("description") or row.get("payee") or ""


def fetch(period, route, *, allow_empty=False):
    params = dict(organization_id=route.organization_id, account_id=route.bank_id,
                  date_start=str(period.start), date_end=str(period.end), sort_column="date", per_page=200)
    deadline = monotonic() + 21
    rows = []
    try:
        with httpx.Client(trust_env=False, follow_redirects=False) as client:
            token = access(client, route, deadline)
            renewed = False
            for page in range(1, 7):
                while True:
                    headers = {"Authorization": "Zoho-oauthtoken " + token.get_secret_value()}
                    response = client.get(URL, params={**params, "page": page}, headers=headers, timeout=timeout(deadline))
                    if response.status_code != 401 or not route.refresh_token or renewed:
                        break
                    token = access(client, route, deadline, rejected=token)
                    renewed = True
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
                    row = movement(item, period, route)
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
        if allow_empty:
            return None
        raise HTTPException(422, "No eligible Zoho entries in this period.")
    stream = StringIO()
    writer = csv.writer(stream)
    writer.writerow(["Reference", "Date", "Amount", "Category", "Description"])
    writer.writerows(sorted(rows, key=lambda r: (r[1], r[0])))
    if stream.tell() > 1_000_000:
        raise HTTPException(422, "Choose a shorter period.")
    return stream.getvalue()


def review(db, member, period):
    _, routes = destinations(member)
    route = routes.get(period.account_id)
    if not route:
        raise HTTPException(403, "No Zoho connection available for this account.")
    account = db.scalar(select(FinancialAccount).where(
        FinancialAccount.organization_id == member.organization_id,
        FinancialAccount.id == period.account_id, FinancialAccount.is_active.is_(True)))
    if not account:
        raise HTTPException(404, "Active account not found.")
    if not account.opening_date <= period.start <= period.end <= business_today() or (period.end-period.start).days > 30:
        raise HTTPException(422, "Choose up to 31 days within the account history, through today.")
    # Fetch again on confirmation. Only the server can label entries as Zoho.
    content = fetch(period, route)
    args = dict(account_id=period.account_id, csv_text=content, layout="signed")
    if isinstance(period, Approval):
        payload = Confirmation(**args, preview=period.preview, decisions=period.decisions, closing=period.closing)
    else:
        payload = Statement(**args)
    return reconcile(db, member, payload, source="zoho")
