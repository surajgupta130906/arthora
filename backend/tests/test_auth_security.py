import runpy
import time
from datetime import timedelta
from pathlib import Path

import pyotp
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from app.core.config import Settings
from app.modules.auth import controls, mail
from app.modules.auth.models import AuthSession, Factor, MailCode, SecurityEvent, User
from app.modules.auth.security import utc_now
from sqlalchemy import select, text

from .test_workspaces import register, workspace_client

AUTH = "/api/v1/auth/"
EMAIL = "owner@example.com"
PASSWORD = "a long test password"
NEW = "a different test passphrase"
LOGIN = dict(email=EMAIL, password=PASSWORD)
SIGNUP = dict(LOGIN, full_name="Owner", organization_name="Fictional")


def sign(client, **changes):
    return client.post(AUTH + "login", json=dict(LOGIN, **changes))


def headers(response):
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_new_and_legacy_accounts_require_email(workspace_client):
    c, factory = workspace_client
    r = c.post(AUTH + "register", json=SIGNUP)
    assert (
        r.status_code == 201 and r.json() == {"step": "verify"} and r.headers["cache-control"] == "no-store"
    )
    code = mail.mailbox(EMAIL, "verify").read_text()
    assert sign(c).json() == {"step": "verify"}
    assert sign(c, email_code="wrong").status_code == 400
    with factory() as db:
        assert not db.scalar(select(AuthSession))
        assert code not in db.scalar(select(MailCode)).digest
    session = headers(sign(c, email_code=code))
    assert c.get(AUTH + "me", headers=session).status_code == 200
    with factory.begin() as db:
        assert not db.scalar(select(MailCode))
        db.scalar(select(User)).email_verified_at = None
    assert c.get(AUTH + "me", headers=session).status_code == 401
    assert sign(c).json() == {"step": "verify"}
    fresh = headers(sign(c, email_code=mail.mailbox(EMAIL, "verify").read_text()))
    assert c.get(AUTH + "me", headers=session).status_code == 401
    assert c.get(AUTH + "me", headers=fresh).status_code == 200


def test_expired_code_and_attempt_limit(workspace_client):
    c, factory = workspace_client
    c.post(AUTH + "register", json=SIGNUP)
    code = mail.mailbox(EMAIL, "verify").read_text()
    for _ in range(5):
        assert sign(c, email_code="wrong").status_code == 400
    assert sign(c, email_code=code).status_code == 400
    with factory.begin() as db:
        row = db.scalar(select(MailCode))
        row.attempts = 0
        row.expires_at = utc_now() - timedelta(seconds=1)
    assert sign(c, email_code=code).status_code == 400


def test_password_reset_replay_and_revocation(workspace_client):
    c, _ = workspace_client
    h, _, _ = register(c, EMAIL, "Owner")
    unknown = c.post(AUTH + "forgot-password", json={"email": "none@example.com"})
    known = c.post(AUTH + "forgot-password", json={"email": EMAIL})
    assert known.status_code == unknown.status_code == 202 and known.json() == unknown.json()
    code = mail.mailbox(EMAIL, "reset").read_text()
    payload = dict(email=EMAIL, email_code=code, new_password=NEW)
    assert c.post(AUTH + "reset-password", json=payload).status_code == 204
    assert c.post(AUTH + "reset-password", json=payload).status_code == 400
    assert c.get(AUTH + "me", headers=h).status_code == 401
    assert sign(c).status_code == 401
    assert "access_token" in sign(c, password=NEW).json()


def test_session_ownership_and_change_password(workspace_client):
    c, _ = workspace_client
    h, _, _ = register(c, EMAIL, "Owner")
    other, _, _ = register(c, "second@example.com", "Other")
    second = headers(sign(c))
    profile = c.get(AUTH + "security", headers=h).json()
    assert len(profile["sessions"]) == 2 and "token_hash" not in str(profile)
    sid = next(x["id"] for x in profile["sessions"] if not x["current"])
    assert c.delete(AUTH + "sessions/" + str(sid), headers=other).status_code == 404
    assert c.delete(AUTH + "sessions/" + str(sid), headers=h).status_code == 204
    assert c.get(AUTH + "me", headers=second).status_code == 401
    third = headers(sign(c))
    assert c.delete(AUTH + "sessions/others", headers=h).status_code == 204
    assert c.get(AUTH + "me", headers=third).status_code == 401
    assert (
        c.post(
            AUTH + "change-password", headers=h, json=dict(password=PASSWORD, new_password=NEW)
        ).status_code
        == 204
    )
    assert c.get(AUTH + "me", headers=h).status_code == 401
    assert c.get(AUTH + "me", headers=other).status_code == 200
    updated = c.get(AUTH + "security", headers=headers(sign(c, password=NEW))).json()
    assert any("Password changed" in e["action"] for e in updated["events"])


def test_factor_enrollment_replay_recovery_and_disable(workspace_client, monkeypatch):
    c, factory = workspace_client
    h, _, _ = register(c, EMAIL, "Owner")
    second = headers(sign(c))

    def action(endpoint, code=""):
        return c.post(AUTH + "factor/" + endpoint, headers=h, json=dict(password=PASSWORD, factor_code=code))

    setup = action("setup").json()
    assert setup["qr"].startswith("data:image/svg+xml;base64,")
    now = int(time.time())

    class Clock:
        @staticmethod
        def time():
            return now

    monkeypatch.setattr(controls, "time", Clock)
    otp = pyotp.TOTP(setup["secret"])
    assert action("enable", "wrong").status_code == 400
    codes = action("enable", otp.at(now)).json()["codes"]
    assert len(set(codes)) == 8 and setup["secret"] not in str(codes)
    with factory() as db:
        row = db.scalar(select(Factor))
        assert setup["secret"] not in row.encrypted_secret and codes[0] not in row.recoveries
    assert c.get(AUTH + "me", headers=second).status_code == 401
    assert sign(c).json() == {"step": "factor"}
    assert sign(c, factor_code=otp.at(now)).status_code == 400
    now += 30
    assert "access_token" in sign(c, factor_code=otp.at(now)).json()
    assert "access_token" in sign(c, factor_code=codes[0]).json()
    assert sign(c, factor_code=codes[0]).status_code == 400
    assert c.get(AUTH + "security", headers=h).json()["remaining"] == 7
    c.post(AUTH + "forgot-password", json={"email": EMAIL})
    assert (
        c.post(
            AUTH + "reset-password",
            json=dict(email=EMAIL, email_code=mail.mailbox(EMAIL, "reset").read_text(), new_password=NEW),
        ).status_code
        == 400
    )
    assert action("disable", codes[1]).status_code == 204
    assert not c.get(AUTH + "security", headers=h).json()["two_factor"]


def test_limits_validation_and_cleanup(workspace_client):
    c, factory = workspace_client
    response = sign(c, password="secret")
    assert response.status_code == 422 and "secret" not in response.text
    for _ in range(4):
        assert c.post(AUTH + "forgot-password", json={"email": EMAIL}).status_code == 202
    r = c.post(AUTH + "forgot-password", json={"email": EMAIL})
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0
    h, _, _ = register(c, EMAIL, "Owner")
    with factory.begin() as db:
        db.scalar(select(AuthSession)).expires_at = utc_now() - timedelta(seconds=1)
    with factory() as db:
        controls.cleanup(db)
        assert not db.scalar(select(AuthSession)) and db.scalar(select(SecurityEvent))
    assert c.get(AUTH + "me", headers=h).status_code == 401


def test_production_requires_private_configuration():
    with pytest.raises(ValueError, match="Hosted authentication"):
        Settings(APP_ENV="production", DB_SSL=True, AUTH_MAIL_MODE="local")


def test_auth_migration_preserves_existing_session(workspace_client, monkeypatch):
    _, factory = workspace_client
    migration = Path(__file__).parents[1] / "alembic/versions/f71ac02e86bd_account_security.py"
    m = runpy.run_path(str(migration))
    with factory.begin() as db:
        conn = db.connection()
        monkeypatch.setitem(m["upgrade"].__globals__, "op", Operations(MigrationContext.configure(conn)))
        m["downgrade"]()
        db.execute(
            text(
                "INSERT INTO users (id,email,full_name,password_hash) VALUES (1,'test@example.com','test','placeholder')"
            )
        )
        db.execute(
            text(
                "INSERT INTO auth_sessions (id,user_id,token_hash,expires_at) VALUES (1,1,'placeholder','2030-01-01')"
            )
        )
        m["upgrade"]()
        assert db.get(AuthSession, 1).device is None and db.get(User, 1).email_verified_at is None


def test_login_limits_normalize_email_and_expire(workspace_client, monkeypatch):
    c, _ = workspace_client
    register(c, EMAIL, "Owner")
    now = utc_now() + timedelta(minutes=11)
    monkeypatch.setattr(controls, "utc_now", lambda: now)
    for _ in range(10):
        assert sign(c, password=NEW).status_code == 401
    response = sign(c, email=EMAIL.upper())
    assert response.status_code == 429 and int(response.headers["retry-after"]) > 0
    assert PASSWORD not in response.text
    now += timedelta(minutes=10)
    assert "access_token" in sign(c).json()


def test_smtp_delivery_uses_tls_before_login_and_never_returns_code(workspace_client, monkeypatch):
    from unittest.mock import MagicMock

    from pydantic import SecretStr

    c, _ = workspace_client
    transport = MagicMock()
    monkeypatch.setattr(mail.smtplib, "SMTP", transport)
    monkeypatch.setattr("app.modules.auth.domains.check_route", lambda email: None)
    for k, v in dict(
        AUTH_MAIL_MODE="smtp",
        SMTP_HOST="mail.example.com",
        SMTP_PORT=587,
        SMTP_FROM="sender@example.com",
        SMTP_USERNAME="sender",
        SMTP_PASSWORD=SecretStr("test"),
    ).items():
        monkeypatch.setattr(mail.settings, k, v)
    result = c.post(AUTH + "register", json=SIGNUP)
    transport.assert_called_once_with("mail.example.com", 587, timeout=12)
    smtp = transport.return_value.__enter__.return_value
    assert [x[0] for x in smtp.method_calls] == ["starttls", "login", "send_message"]
    msg = smtp.send_message.call_args.args[0]
    assert msg["To"] == EMAIL and msg["From"] == "sender@example.com"
    code = msg.get_body(preferencelist=("plain",)).get_content().split()[1]
    assert len(code) == 8 and code.isdigit() and code not in result.text
    assert not mail.mailbox(EMAIL, "verify").exists()
    assert "access_token" in sign(c, email_code=code).json()
