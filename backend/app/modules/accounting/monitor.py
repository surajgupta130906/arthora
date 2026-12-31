"""Opt-in Zoho checks. Only aggregate preview results are retained."""
from collections import Counter
from datetime import timedelta
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import inspect, or_, select, update

from app.core.dates import business_today
from app.modules.auth.models import User
from app.modules.auth.security import utc_now
from app.modules.finance.models import FinancialAccount
from app.modules.organizations.models import Membership, MembershipRole, Organization
from app.modules.workspace.history import commit, log
from . import zoho
from .models import ZohoSchedule as Schedule
from .statements import Statement, digest, reconcile
from .zoho_access import destinations


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    hours: Literal[0, 1, 6, 24]
    days: Literal[1, 7, 14, 30]


def stamp(value):
    return value.isoformat(timespec="seconds")+"Z" if value else None


def binding(route):
    # A server-side remap requires fresh approval even if the local ID is unchanged.
    return digest(f"{route.organization_id}:{route.bank_id}")


def context(db, org, account, owner):
    result = db.execute(select(Membership, FinancialAccount.opening_date)
        .join(Organization, Organization.id == Membership.organization_id)
        .join(User, User.id == Membership.user_id)
        .join(FinancialAccount, FinancialAccount.organization_id == Organization.id)
        .where(Organization.id == org, Organization.is_active.is_(True), Organization.is_demo.is_(False),
               Membership.user_id == owner, Membership.role == MembershipRole.OWNER, User.is_active.is_(True),
               FinancialAccount.id == account, FinancialAccount.is_active.is_(True))).first()
    if result:
        member, opening = result
        route = destinations(member)[1].get(account)
        if route:
            return member, opening, route
    return None


def access(db, member, account):
    target = context(db, member.organization_id, account, member.user_id)
    if not target:
        raise HTTPException(403, "Choose an active Zoho destination as its workspace owner.")
    if not inspect(db.connection()).has_table(Schedule.__tablename__):
        raise HTTPException(503, "Apply the Iteration 6.4 migration to enable scheduled checks.")
    return binding(target[2])


def status(db, member, account):
    key = access(db, member, account)
    row = db.get(Schedule, account, populate_existing=True)
    now = utc_now()
    if not row or row.route_key != key:
        return dict(hours=0, days=7, running=False, overdue=False, failures=0, next_at=None,
                    last_success=None, recent=[], remapped=bool(row))
    running = bool(row.lease_until and row.lease_until > now)
    return dict(hours=row.hours, days=row.days, running=running, remapped=False,
                overdue=bool(not running and row.next_at and row.next_at < now-timedelta(minutes=3)),
                next_at=stamp(row.next_at), last_success=stamp(row.last_success),
                failures=row.failures, recent=row.recent)


def configure(db, member, account, prefs):
    key = access(db, member, account)
    row = db.get(Schedule, account, with_for_update=True)
    if not row:
        row = Schedule(account_id=account, organization_id=member.organization_id, version=0)
        db.add(row)
    if row.route_key != key:
        row.recent, row.last_success, row.failures = [], None, 0
    row.route_key, row.owner_id = key, member.user_id
    row.hours, row.days = prefs.hours, prefs.days
    row.version += 1
    row.lease_until = None
    row.next_at = utc_now() if prefs.hours else None
    log(db, member, "Changed Zoho check schedule", dict(account_id=account, **prefs.model_dump()))
    commit(db)
    return status(db, member, account)


def claim(db, account, manual):
    now = utc_now()
    row = db.get(Schedule, account, populate_existing=True)
    if not row or not row.hours or (not manual and (not row.next_at or row.next_at > now)):
        return None
    version = row.version + 1
    values = row.organization_id, row.owner_id, row.route_key, row.days, row.hours, version
    # Release the DB connection before the network call. Only this version may finish.
    changed = db.execute(update(Schedule).where(Schedule.account_id == account,
        Schedule.version == row.version, or_(Schedule.lease_until.is_(None), Schedule.lease_until <= now))
        .values(version=version, lease_until=now+timedelta(minutes=3))
        .execution_options(synchronize_session=False))
    db.commit()
    return values if changed.rowcount == 1 else None


def summary(db, member, account, content):
    counts = Counter()
    if content is not None:
        # Always construct a preview request, never a Confirmation.
        request = Statement(account_id=account, csv_text=content, layout="signed")
        preview = reconcile(db, member, request, source="zoho")
        if preview["errors"] and not any(r.get("conflict") for r in preview["rows"]):
            raise HTTPException(422, "Review this date range manually.")
        counts.update(r["status"] for r in preview["rows"])
    return {key: counts[key] for key in ("new", "review", "conflict", "known")}


def run(db, account, *, manual=False):
    job = claim(db, account, manual)
    if not job:
        return "skipped"
    org, owner, key, days, hours, version = job
    today = business_today()
    record = {"source": "manual" if manual else "worker", "end": str(today)}
    outcome = "disconnected"
    target = context(db, org, account, owner)
    if target and binding(target[2]) == key:
        _, opening, route = target
        start = max(opening, today-timedelta(days=days-1))
        record["start"] = str(start)
        db.rollback()
        try:
            if start > today:
                raise HTTPException(422)
            period = zoho.Period(account_id=account, start=start, end=today)
            content = zoho.fetch(period, route, allow_empty=True)
            target = context(db, org, account, owner)
            if target and binding(target[2]) == key:
                record.update(summary(db, target[0], account, content))
                outcome = "ok"
        except HTTPException as exc:
            outcome = {429: "rate_limit", 503: "access", 504: "timeout",
                       422: "review_range"}.get(exc.status_code, "provider_error")
        except ValueError:
            outcome = "review_range"
    db.rollback()
    row = db.get(Schedule, account, populate_existing=True, with_for_update=True)
    if not row or row.version != version:
        db.rollback()
        return "superseded"
    now = utc_now()
    record.update(at=stamp(now), outcome=outcome)
    row.recent = [record, *row.recent[:4]]
    row.lease_until = None
    row.version += 1
    if outcome == "ok":
        row.last_success, row.failures = now, 0
    else:
        row.failures += 1
    if outcome == "disconnected":
        row.hours = 0
    delay = timedelta(hours=hours)
    if outcome in {"provider_error", "timeout", "rate_limit"}:
        delay = min(delay, timedelta(minutes=15 * 2**min(6, row.failures-1)))
    row.next_at = now + delay if row.hours else None
    db.commit()
    return outcome


def check_now(db, member, account):
    key = access(db, member, account)
    row = db.get(Schedule, account)
    if not row or row.route_key != key or not row.hours:
        raise HTTPException(409, "Enable the schedule for this destination first.")
    if run(db, account, manual=True) == "skipped":
        raise HTTPException(409, "A check is already running. Refresh the status shortly.")
    return status(db, member, account)
