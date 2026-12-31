"""Back up and upgrade an existing local Arthora 7 / 7.1 database on Windows."""

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

BASE = Path(__file__).resolve().parent
BEFORE, AFTER = "f71ac02e86bd", "6a2bf71ec908"
LOCAL = ("127.0.0.1", 3306, "arthora_dev", "arthora_dev")


def local_revision(engine):
    try:
        with engine.connect() as conn:
            if conn.scalar(text("SELECT DATABASE()")) != LOCAL[2]:
                raise SystemExit("Unexpected database. No migration started.")
            return conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    except SQLAlchemyError:
        raise SystemExit("Check your local MySQL credentials and Alembic revision.") from None


def upgrade(engine, folder):
    revision = local_revision(engine)
    if revision == AFTER:
        print("Already at Iteration 7.2. No changes required.")
        return
    if revision != BEFORE:
        raise SystemExit("Expected f71ac02e86bd. Check the local schema before upgrading.")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = folder / f"arthora_dev-{datetime.now():%Y%m%d-%H%M%S-%f}.sql"
    print("Back up arthora_dev. Enter your local MySQL password at the mysqldump prompt.", flush=True)
    try:
        dump = subprocess.run(
            [
                "mysqldump",
                "--no-defaults",
                "-h",
                LOCAL[0],
                "-P",
                str(LOCAL[1]),
                "-u",
                LOCAL[3],
                "-p",
                "--single-transaction",
                "--no-tablespaces",
                "--set-gtid-purged=OFF",
                f"--result-file={file}",
                LOCAL[2],
            ]
        )
    except OSError:
        raise SystemExit("Cannot start mysqldump. Check MySQL tools on PATH.") from None
    if dump.returncode or not file.is_file() or not file.stat().st_size:
        raise SystemExit("Backup failed. Migration stopped.")
    print("Backup saved at", file, flush=True)
    if local_revision(engine) != BEFORE:
        raise SystemExit("Schema changed during backup. Migration stopped.")
    result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", AFTER], cwd=BASE)
    if result.returncode or local_revision(engine) != AFTER:
        raise SystemExit("Upgrade not confirmed. Preserve the backup and inspect the Alembic output.")
    print("Verified local revision", AFTER)


def main():
    os.environ.update(MIGRATION_TARGET="local", APP_ENV="development", AUTH_MAIL_MODE="local")
    from app.core.config import settings

    if (settings.DB_HOST, settings.DB_PORT, settings.DB_NAME, settings.DB_USER) != LOCAL:
        raise SystemExit("Only arthora_dev as arthora_dev on 127.0.0.1 port 3306 is supported.")
    os.environ.update(
        MIGRATION_DB_HOST=LOCAL[0],
        MIGRATION_DB_PORT=str(LOCAL[1]),
        MIGRATION_DB_NAME=LOCAL[2],
        MIGRATION_DB_USER=LOCAL[3],
        MIGRATION_DB_PASSWORD=settings.DB_PASSWORD.get_secret_value(),
    )
    from app.database.engine import engine

    upgrade(engine, Path.home() / "Arthora-Backups")


if __name__ == "__main__":
    main()
