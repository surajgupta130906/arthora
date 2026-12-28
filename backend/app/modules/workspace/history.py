"""Append-only financial activity. Changes and their evidence share a commit."""
import json
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.modules.budgets.models import WorkspaceEvent


def snapshot(row):
    return {col.key: getattr(row, col.key) for col in inspect(type(row)).column_attrs
            if col.key != "posting_key"}


def log(db, member, action, detail, dedup=None):
    db.add(WorkspaceEvent(organization_id=member.organization_id, user_id=member.user_id,
        action=action, detail=json.loads(json.dumps(detail, default=str)), dedup=dedup,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None)))


def commit(db):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Already recorded or changed. Refresh before retrying.") from exc
