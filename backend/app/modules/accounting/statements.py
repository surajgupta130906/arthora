"""File adapters for signed and separate debit/credit statements in INR."""
import csv
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import json
import re
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError

from app.core.dates import business_today
from app.modules.finance.models import FinancialAccount, Transaction
from app.modules.finance.service import active_transactions, locked_balance
from app.modules.workspace.history import log
from .models import StatementLink


CellChanges = Annotated[dict[str, Annotated[str, Field(max_length=500)]], Field(min_length=1, max_length=6)]


class Statement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: int = Field(gt=0)
    csv_text: str = Field(min_length=1, max_length=1_000_000)
    layout: Literal["signed", "split"]
    mapping: dict[str, str] = Field(default_factory=dict, max_length=7)
    edits: dict[int, CellChanges] = Field(default_factory=dict, max_length=1000)
    exclude_conflicts: set[Annotated[int, Field(gt=1)]] = Field(default_factory=set, max_length=1000)


class Confirmation(Statement):
    closing: str | None = Field(default=None, pattern=r"^-?[0-9]{1,15}(\.[0-9]{1,4})?$")
    preview: str = Field(min_length=64, max_length=64)
    decisions: dict[int, int] = Field(default_factory=dict, max_length=1000)


ALIASES = {
    "reference": ["reference", "referenceid", "transactionid", "refno", "referenceno", "utr", "id"],
    "date": ["date", "transactiondate", "txndate", "valuedate"],
    "amount": ["amount", "signedamount", "amountinr"],
    "debit": ["debit", "withdrawal", "withdrawalamt", "debitamount"],
    "credit": ["credit", "deposit", "depositamt", "creditamount"],
    "category": ["category", "ledger", "head"],
    "description": ["description", "narration", "particulars", "remarks", "details"],
}


def digest(text):
    return sha256(text.encode()).hexdigest()


def number(value):
    # Require valid digit grouping so that a misplaced comma cannot change the amount.
    if not re.fullmatch(r"[+-]?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]{1,4})?", value):
        raise ValueError("Use INR numbers with up to four decimal places.")
    amount = Decimal(value.replace(",", ""))
    if abs(amount) >= 10**15:
        raise ValueError("Amount too large.")
    return amount


def signed(row):
    return number(row["amount"])


def split(row):
    debit, credit = (number(row[k] or "0") for k in ("debit", "credit"))
    if debit < 0 or credit < 0 or bool(debit) == bool(credit):
        raise ValueError("Use exactly one positive debit or credit.")
    return credit - debit


ADAPTERS = {"signed": (signed, ["amount"]), "split": (split, ["debit", "credit"])}


def statement_reader(text):
    stream = StringIO(text.lstrip("\ufeff \t\r\n"), newline="")
    first = stream.readline()
    marker = re.fullmatch(r"sep=([,;\t])", first.rstrip("\r\n"), re.IGNORECASE)
    if marker:
        delimiter = marker[1]
    else:
        stream.seek(0)
        # Infer only from the header. Amounts may contain grouping commas.
        delimiter = ","
        for candidate in (",", ";", "\t"):
            try:
                if len(next(csv.reader([first], delimiter=candidate, strict=True))) > 1:
                    delimiter = candidate
                    break
            except csv.Error:
                continue
    return csv.reader(stream, delimiter=delimiter, strict=True)


def detect_columns(fields, headers):
    normalized = {h: re.sub("[^a-z0-9]", "", h.lower()) for h in headers}
    mapping = {k: next((h for h in headers if normalized[h] in ALIASES[k]), "") for k in fields}
    # Prefer a transaction identifier over a bank code when both are present.
    if not mapping["reference"]:
        mapping["reference"] = next((h for h in headers if normalized[h] == "bankcode"), "")
    return mapping


def preview_layout(payload, headers):
    # Only recover a stale selection when the two formats are unambiguous.
    # Never reinterpret a manual amount, a working custom mapping or mixed headers.
    if any(set(edit).intersection(("amount", "debit", "credit")) for edit in payload.edits.values()):
        return payload.layout
    if any(payload.mapping.get(k) in headers for k in ADAPTERS[payload.layout][1]):
        return payload.layout
    found = detect_columns(["reference", "amount", "debit", "credit"], headers)
    if found["amount"] and not (found["debit"] or found["credit"]):
        return "signed"
    if not found["amount"] and found["debit"] and found["credit"]:
        return "split"
    return payload.layout


def read_statement(payload, account, *, editable=True, detect_layout=False):
    reader = statement_reader(payload.csv_text)
    try:
        headers = [h.strip() for h in next(reader, [])]
        if len(headers) == 1:
            raise HTTPException(422, "Only one column found. Export as CSV with comma, semicolon or tab separators.")
        if not headers or len(headers) > 80 or any(not h or len(h) > 120 for h in headers) or len(set(headers)) != len(headers):
            raise HTTPException(422, "Use a CSV header with unique, non-empty column names.")
        layout = preview_layout(payload, headers) if detect_layout else payload.layout
        convert, money_fields = ADAPTERS[layout]
        fields = ["reference", "date", *money_fields, "category", "description"]
        mapping = payload.mapping or detect_columns(fields, headers)
        if layout != payload.layout:
            mapping = detect_columns(fields, headers)
            for k in ("reference", "date", "category", "description"):
                if payload.mapping.get(k) in headers:
                    mapping[k] = payload.mapping[k]
        if any(set(changes) - set(fields) for changes in payload.edits.values()):
            raise HTTPException(422, "Edit only fields in the selected amount format.")
        if set(mapping) - set(fields):
            raise HTTPException(422, "The mapping does not match the amount format. Reset the mapping and preview again.")
        used = [h for h in mapping.values() if h]
        mapping = {k: mapping.get(k) if mapping.get(k) in headers else "" for k in fields}
        response = {"layout": layout, "columns": headers, "mapping": mapping, "rows": [], "errors": [], "sample": []}
        if set(used) - set(headers):
            response["errors"].append("Column names changed. Check the missing fields and preview again.")
        if len(used) != len(set(used)):
            response["errors"].append("A column is selected twice. Choose a different column for each field.")
        # Keep original cells separate from draft values. Never store the file in history.
        records = []
        for line, cells in enumerate(reader, 2):
            if line > 1001:
                raise HTTPException(422, "Split files into at most 1,000 rows.")
            if not cells:
                continue
            if len(response["sample"]) < 3:
                response["sample"].append([v[:100] for v in cells[:len(headers)]])
            if len(cells) != len(headers):
                response["errors"].append(f"Row {line} · Wrong number of columns.")
                continue
            records.append({"line": line, "cells": cells})
        if editable:
            response["source_rows"] = records
        if payload.edits.keys() - {r["line"] for r in records}:
            response["errors"].append("A corrected row is missing. Reload the original file.")
        missing = []
        for k in fields[:-2]:
            if mapping[k]:
                continue
            # A custom debit is only needed on outgoing rows. split() validates
            # that each row has exactly one nonzero side after edits are applied.
            provided = [k in payload.edits.get(r["line"], {}) for r in records]
            if not (any(provided) if k in ("debit", "credit") else all(provided)):
                missing.append(k)
        if missing:
            names = {"reference": "Unique reference", "date": "Date", "amount": "Signed amount",
                     "debit": "Debit", "credit": "Credit"}
            response["errors"].append("Choose columns for " + ", ".join(names[k] for k in missing) + ".")
            other = "split" if layout == "signed" else "signed"
            alternatives = ADAPTERS[other][1]
            detected = detect_columns(["reference", *alternatives], headers)
            if set(missing).intersection(money_fields) and all(detected[k] for k in alternatives):
                hint = "Debit and credit columns" if other == "split" else "Signed"
                response["errors"].append(f"Try {hint} under Amount format.")
        if response["errors"]:
            return response
        seen = set()
        today = business_today()
        for record in records:
            line = record["line"]
            values = dict(zip(headers, record["cells"]))
            original = {k: values.get(mapping[k], "").strip() for k in fields}
            changes = payload.edits.get(line, {})
            row = {**original, **{k: value.strip() for k, value in changes.items()}}
            try:
                ref = row["reference"]
                if not ref or len(ref) > 150 or len(row["category"]) > 100 or len(row["description"]) > 500:
                    raise ValueError("Check reference (1–150), category (100) and description (500 characters).")
                key = digest(ref.casefold())
                if key in seen:
                    raise ValueError("Repeated reference in this file.")
                seen.add(key)
                raw = row["date"]
                try:
                    fmt = "%Y-%m-%d" if "-" in raw else "%d/%m/%Y"
                    date = datetime.strptime(raw, fmt).date()
                except ValueError:
                    raise ValueError("Use YYYY-MM-DD or DD/MM/YYYY.") from None
                if not account.opening_date <= date <= today:
                    raise ValueError("Date outside the account history or in the future.")
                amount = convert(row)
                if not amount:
                    raise ValueError("Amount must be nonzero.")
                parsed = dict(line=line, reference=ref, date=str(date), amount=str(amount),
                              category=row["category"] or "Uncategorised", description=row["description"])
                if changes:
                    parsed["edited"] = sorted(changes)
                    if original["reference"] and original["reference"] != ref:
                        parsed["original_reference"] = original["reference"]
                response["rows"].append(parsed)
            except ValueError as exc:
                response["errors"].append(f"Row {line} · {exc}")
    except csv.Error:
        raise HTTPException(422, "Malformed CSV. Check quotation marks and field lengths.") from None
    if not response["rows"] and not response["errors"]:
        response["errors"].append("No data rows found.")
    return response


def entry(tx):
    amount = tx.amount if tx.transaction_type == "inflow" else -tx.amount
    return dict(id=tx.id, date=str(tx.transaction_date), amount=format(amount, ".4f"), account_id=tx.account_id)


def reconcile(db, member, payload: Statement, *, source="csv", detect_layout=False):
    write = isinstance(payload, Confirmation)
    org = member.organization_id
    if not inspect(db.connection()).has_table("statement_links"):
        raise HTTPException(503, "Statement imports need the Iteration 6 migration (d604f8ab72c1).")
    def read(query):
        return db.scalars(query.with_for_update() if write else query)
    account = read(select(FinancialAccount).where(FinancialAccount.organization_id == org,
                   FinancialAccount.id == payload.account_id, FinancialAccount.is_active.is_(True))).first()
    if not account:
        raise HTTPException(404, "Active account not found.")
    result = read_statement(payload, account, editable=source == "csv",
                            detect_layout=detect_layout and not write and source == "csv")
    if result["errors"]:
        if write:
            raise HTTPException(422, "Correct all rows before confirming.")
        return result
    links = read(select(StatementLink).where(StatementLink.organization_id == org)).all()
    by_key = {link.reference_key: link.transaction_id for link in links if link.account_id == account.id}
    # A ledger entry may have moved accounts since reconciliation.
    linked = {link.transaction_id for link in links}
    existing = {}
    transactions = {}
    candidates = defaultdict(list)
    rows = result["rows"]
    dates = {datetime.fromisoformat(r["date"]).date() for r in rows}
    for t in read(active_transactions(org).where(Transaction.account_id == account.id,
                          Transaction.transaction_date.in_(dates)).order_by(Transaction.id)):
        value = t.amount if t.transaction_type == "inflow" else -t.amount
        match = str(t.transaction_date), value
        existing[t.id] = match
        transactions[t.id] = t
        candidates[match].append(dict(id=t.id, linked=t.id in linked, category=t.category,
                                      description=t.description or ""))
    balance = locked_balance(db, account, business_today()) if write else account.opening_balance + sum(
        (t.amount if t.transaction_type == "inflow" else -t.amount for t in db.scalars(
            active_transactions(org, include_adjustments=True).where(Transaction.account_id == account.id,
                Transaction.transaction_date.between(account.opening_date, business_today())))), Decimal(0))
    result["balance"] = str(balance)
    result["matches"] = {}
    conflicts = {}
    for row in rows:
        key = digest(row["reference"].casefold())
        match = row["date"], Decimal(row["amount"])
        original_key = digest(row.get("original_reference", row["reference"]).casefold())
        if original_key != key and original_key in by_key and key not in by_key:
            conflicts[row["line"]] = ("reference", by_key[original_key])
        elif key in by_key:
            if existing.get(by_key[key]) != match:
                conflicts[row["line"]] = ("changed", by_key[key])
            else:
                row.update(status="known", transaction_id=by_key[key])
        elif candidates[match]:
            group = str(candidates[match][0]["id"])
            result["matches"][group] = candidates[match]
            row.update(status="review", group=group)
        else:
            row.update(status="new")
    # A conflict can involve a different date or a moved, reversed or deleted entry.
    # Only fetch active transactions for this workspace, including on confirmation.
    ids = {tx for _, tx in conflicts.values() if tx is not None} - transactions.keys()
    if ids:
        transactions.update({t.id: t for t in read(active_transactions(org).where(Transaction.id.in_(ids)))})
    excluded = payload.exclude_conflicts
    if excluded and (source != "csv" or excluded - conflicts.keys()):
        raise HTTPException(409, "The conflicting rows changed. Clear exclusions and preview again.")
    for row in rows:
        line = row["line"]
        if line not in conflicts:
            continue
        reason, tx_id = conflicts[line]
        tx = transactions.get(tx_id)
        if not tx and reason == "changed":
            reason = "unavailable"
        row.update(status="excluded" if line in excluded else "conflict",
                   conflict=reason, recorded=entry(tx) if tx else None)
        if line not in excluded:
            message = ("This original reference is already recorded. Restore it to avoid a duplicate."
                       if reason == "reference" else "Reference already used with a changed or removed entry.")
            result["errors"].append(f"Row {line} · {message}")
    result["preview"] = digest(json.dumps([org, account.id, source, result["layout"], result], sort_keys=True))
    if not write:
        return result
    if result["errors"] or payload.preview != result["preview"]:
        raise HTTPException(409, "The file or ledger changed. Preview it again.")
    if set(payload.decisions) != {r["line"] for r in rows if r["status"] == "review"}:
        raise HTTPException(422, "Decide how to handle every potential match.")
    created, matched, used, pending = [], [], set(), []
    for row in rows:
        if row["status"] in ("known", "excluded"):
            continue
        decision = payload.decisions.get(row["line"], 0)
        if decision:
            options = result["matches"][row["group"]]
            if decision == -1 and any(t["linked"] for t in options):
                continue
            if decision in used or decision not in {t["id"] for t in options if not t["linked"]}:
                raise HTTPException(409, "Select each matching ledger entry only once.")
            used.add(decision)
            matched.append(decision)
            pending.append((row, decision))
        else:
            value = Decimal(row["amount"])
            tx = Transaction(organization_id=org, account_id=account.id, amount=abs(value),
                transaction_type="inflow" if value > 0 else "outflow", transaction_date=datetime.fromisoformat(row["date"]).date(),
                category=row["category"], description=row["description"] or None)
            created.append(tx)
            pending.append((row, tx))
    if not pending:
        raise HTTPException(409, "All references were already reconciled.")
    change = sum((t.amount if t.transaction_type == "inflow" else -t.amount for t in created), Decimal(0))
    after = balance + change
    if payload.closing is not None and Decimal(payload.closing) != after:
        raise HTTPException(409, "Projected cash differs from the statement balance. Check the entries.")
    try:
        db.add_all(created)
        db.flush()
        # Retire superseded reference keys too. Replaying the unedited file must
        # not create fresh cash when both reference and amount/date were changed.
        reserved = set(by_key) | {digest(r["reference"].casefold()) for r, _ in pending}
        for row, target in pending:
            if row.get("original_reference"):
                old = digest(row["original_reference"].casefold())
                if old not in reserved:
                    db.add(StatementLink(organization_id=org, account_id=account.id,
                                         reference_key=old, transaction_id=None))
                    reserved.add(old)
            db.add(StatementLink(organization_id=org, account_id=account.id,
                reference_key=digest(row["reference"].casefold()),
                transaction_id=target if isinstance(target, int) else target.id))
        log(db, member, "Reconciled statement", {"account_id": account.id, "layout": payload.layout,
            "account": account.name, "source": source, "change": str(change), "after": str(after),
            "checked": payload.closing is not None,
            "excluded_rows": [{"line": r["line"], "reason": r["conflict"]}
                              for r in rows if r["status"] == "excluded"],
            "entries": [entry(transactions[t] if isinstance(t, int) else t) for _, t in pending],
            "corrected_rows": [{"line": row["line"], "fields": row["edited"]}
                               for row, _ in pending if row.get("edited")],
            "transaction_ids": [t.id for t in created], "matched_ids": matched, "skipped": len(rows)-len(pending)})
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "References changed. Refresh and preview again.") from exc
    return {"created": len(created), "matched": len(matched), "skipped": len(rows)-len(pending)}
