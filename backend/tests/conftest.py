"""Tests use a dummy database configuration and never require a live MySQL server."""
import os

import pytest

os.environ.update(APP_ENV="test", AUTH_APP_URL="http://localhost:5173", AUTH_MAIL_MODE="local", AUTH_SECRET_KEY="")
os.environ["DB_NAME"] = "test"
os.environ["DB_USER"] = "test"
os.environ["DB_PASSWORD"] = "test"


@pytest.fixture(autouse=True)
def offline_accounting(monkeypatch):
    """Keep live Zoho credentials out of test requests."""
    from app.core.config import settings

    for name in ("ZOHO_CONNECTIONS", "ZOHO_ACCESS_TOKEN", "ZOHO_CLIENT_ID", "ZOHO_CLIENT_SECRET"):
        monkeypatch.setattr(settings, name, None)
