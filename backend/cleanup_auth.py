"""Remove expired authentication records and security events older than 90 days."""

from time import time

from app.database.session import SessionLocal
from app.modules.auth.controls import cleanup
from app.modules.auth.mail import LOCAL
from app.modules.auth.local_inbox import refresh
from app.modules.organizations import models  # Register membership mappings.

if __name__ == "__main__":
    with SessionLocal() as db:
        cleanup(db)
    for filename in LOCAL.glob("*.txt"):
        if time() - filename.stat().st_mtime >= 600:
            filename.unlink(missing_ok=True)
    if (LOCAL / "inbox.html").exists():
        refresh(LOCAL)
    print("Expired authentication data cleared.")
