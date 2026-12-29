"""Run workspace inference once, or once a day while this process is running."""
import argparse
from datetime import datetime, timedelta
import json
import time
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.dates import business_today
from app.database.session import SessionLocal
from app.modules.auth import models as auth_models  # Register foreign key targets.
from app.modules.intelligence.workspace import workspace_risk
from app.modules.organizations.models import Organization


def run(org_id):
    with SessionLocal() as db:
        org = db.scalar(select(Organization.id).where(
            Organization.id == org_id, Organization.is_active.is_(True), Organization.is_demo.is_(False)))
        if org is None:
            raise ValueError("Choose an active private workspace.")
        result = workspace_risk(db, org, business_today(), save=True)
        return {k: result[k] for k in ("status", "registry", "quality", "monitoring", "reason") if k in result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--org-id", type=int, required=True)
    parser.add_argument("--daily-at", help="Run now and then daily at HH:MM in India while this worker is running")
    args = parser.parse_args()
    try:
        clock = datetime.strptime(args.daily_at, "%H:%M").time() if args.daily_at else None
    except ValueError:
        parser.error("Use HH:MM for --daily-at")
    while True:
        try:
            print(json.dumps(run(args.org_id), default=str), flush=True)
        except ValueError as error:
            parser.error(str(error))
        except SQLAlchemyError:
            if not clock:
                parser.error("Risk run failed. Check the database and migration revision.")
            print("Database error. Retrying at the next scheduled run.", flush=True)
        if not clock:
            break
        now = datetime.now(ZoneInfo("Asia/Kolkata"))
        target = datetime.combine(now.date(), clock, now.tzinfo)
        if target <= now:
            target += timedelta(days=1)
        time.sleep((target - now).total_seconds())


if __name__ == "__main__":
    main()
