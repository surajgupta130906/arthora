"""Run due read-only Zoho checks once or poll every minute with --watch."""
import argparse
from collections import Counter
import json
from time import sleep

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError

from app.database.session import SessionLocal
from app.modules.accounting import monitor
from app.modules.accounting.models import ZohoSchedule as Schedule


def run_due(factory=SessionLocal, org_id=None):
    now = monitor.utc_now()
    stmt = select(Schedule.account_id).where(Schedule.hours > 0, Schedule.next_at <= now,
        or_(Schedule.lease_until.is_(None), Schedule.lease_until <= now)).order_by(Schedule.next_at)
    if org_id is not None:
        stmt = stmt.where(Schedule.organization_id == org_id)
    with factory() as db:
        accounts = db.scalars(stmt).all()
    results = Counter()
    for account in accounts:
        try:
            with factory() as db:
                results[monitor.run(db, account)] += 1
        except Exception:
            # Do not forward provider exceptions, credentials or statement data to logs.
            results["internal_error"] += 1
    return dict(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--org-id", type=int, help="Limit checks to one workspace")
    args = parser.parse_args()
    while True:
        try:
            results = run_due(org_id=args.org_id)
        except SQLAlchemyError:
            results = {"database_error": "Check the database and 6.4 migration."}
        print(json.dumps({"at": monitor.stamp(monitor.utc_now()), "results": results}), flush=True)
        if not args.watch:
            return int(bool(set(results) - {"ok", "skipped", "superseded"}))
        sleep(60)


if __name__ == "__main__":
    raise SystemExit(main())
