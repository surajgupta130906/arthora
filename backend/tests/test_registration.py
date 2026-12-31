"""Registration and mail-channel integration without live DNS, Gmail or MySQL."""

import runpy
import smtplib
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import dns.resolver
import pytest
import run_gmail
from alembic.migration import MigrationContext
from alembic.operations import Operations
from app.core.config import settings
from app.modules.auth import controls, domains, mail
from app.modules.auth.models import AuthSession, MailCode, User
from app.modules.auth.security import utc_now
from app.modules.organizations.models import Membership, Organization
from sqlalchemy import create_engine, select, text

from . import test_workspaces
from .test_auth_mail import link
from .test_auth_security import AUTH, NEW, SIGNUP, headers, sign
from .test_workspaces import register

workspace_client = test_workspaces.workspace_client

EMAIL = "accounts+first@business.co.in"
MX = [SimpleNamespace(exchange="mail.business.co.in.", preference=10)]


def smtp(monkeypatch, replies):
    server = MagicMock()
    monkeypatch.setattr(settings, "AUTH_MAIL_MODE", "smtp")
    monkeypatch.setattr(settings, "SMTP_FROM", "test@example.com")
    monkeypatch.setattr(mail.smtplib, "SMTP", server)
    dns_mock = MagicMock()
    dns_mock.resolve.side_effect = replies
    monkeypatch.setattr(domains, "resolver", lambda: dns_mock)
    return dns_mock, server.return_value.__enter__.return_value.send_message


def otp(send):
    return send.call_args.args[0].get_body(preferencelist=("plain",)).get_content().split()[1]


@pytest.mark.parametrize(
    "address", ["a..b@domain.com", "a@-sample.com", "a@shop..com", "a@shop.mailinator.com", "a@yopmail.com"]
)
def test_bad_signup_stops_before_storage_or_dns(workspace_client, monkeypatch, address):
    client, db = workspace_client
    dns_mock, send = smtp(monkeypatch, [])
    assert client.post(AUTH + "register", json=dict(SIGNUP, email=address)).status_code == 422
    dns_mock.resolve.assert_not_called()
    send.assert_not_called()
    with db() as s:
        assert not s.scalar(select(User)) and not s.scalar(select(Organization))


@pytest.mark.parametrize("reply", [dns.resolver.NXDOMAIN(), [SimpleNamespace(exchange=".", preference=0)]])
def test_confirmed_missing_mail_route_rejects_signup(workspace_client, monkeypatch, reply):
    client, db = workspace_client
    dns_mock, send = smtp(monkeypatch, [reply])
    assert client.post(AUTH + "register", json=dict(SIGNUP, email=EMAIL)).status_code == 422
    dns_mock.resolve.assert_called_once_with("business.co.in", "MX")
    send.assert_not_called()
    with db() as s:
        assert not s.scalar(select(User))


@pytest.mark.parametrize("failure", [dns.resolver.NoNameservers(), dns.exception.Timeout(), OSError()])
def test_unavailable_dns_still_requires_smtp_proof(workspace_client, monkeypatch, failure, caplog):
    client, db = workspace_client
    _, send = smtp(monkeypatch, [failure])
    if isinstance(failure, OSError):
        monkeypatch.setattr(domains, "resolver", MagicMock(side_effect=failure))
    response = client.post(AUTH + "register", json=dict(SIGNUP, email=EMAIL))
    assert response.status_code == 201 and response.json() == {"step": "verify"}
    send.assert_called_once()
    assert "DNS check inconclusive" in caplog.text and EMAIL not in caplog.text
    code = otp(send)
    assert code not in response.text and not mail.mailbox(EMAIL, "verify").exists()
    assert sign(client, email=EMAIL, email_code="incorrect").status_code == 400
    with db() as s:
        assert s.scalar(select(User)).email_verified_at is None
        assert not s.scalar(select(Organization)) and not s.scalar(select(AuthSession))
    session = headers(sign(client, email=EMAIL, email_code=code))
    assert client.get(AUTH + "security", headers=session).json()["verification_channel"] == "smtp"


def test_dns_fallback_smtp_and_single_workspace(workspace_client, monkeypatch):
    client, db = workspace_client
    dns_mock, send = smtp(
        monkeypatch, [dns.resolver.NoAnswer(), [SimpleNamespace(address="8.8.8.8")], dns.resolver.NoAnswer()]
    )
    assert client.post(AUTH + "register", json=dict(SIGNUP, email=EMAIL)).status_code == 201
    assert [x.args[1] for x in dns_mock.resolve.call_args_list] == ["MX", "A", "TXT"]
    assert not (mail.LOCAL / "inbox.html").exists()
    with db() as s:
        assert not s.scalar(select(Organization)) and not s.scalar(select(AuthSession))
        assert s.scalar(select(User)).pending_until > utc_now()
    assert sign(client, email=EMAIL).json() == {"step": "verify"}
    token = headers(sign(client, email=EMAIL, email_code=otp(send)))
    assert client.get(AUTH + "security", headers=token).json()["verification_channel"] == "smtp"
    assert "access_token" in sign(client, email=EMAIL).json()
    with db() as s:
        assert len(s.scalars(select(Membership)).all()) == 1
        assert len(s.scalars(select(Organization)).all()) == 1
        assert s.scalar(select(User)).pending_until is None


@pytest.mark.parametrize("legacy", [False, True])
def test_local_upgrade_needs_password_and_new_proof(workspace_client, monkeypatch, legacy):
    client, db = workspace_client
    local, org, _ = register(client, EMAIL, "Local")
    if legacy:
        with db.begin() as s:
            s.scalar(select(User)).email_channel = None
    assert client.get(AUTH + "security", headers=local).json()["verification_channel"] == "local"
    client.post(AUTH + "forgot-password", json={"email": EMAIL})
    old_link = link("reset")
    old_otp = mail.mailbox(EMAIL, "reset").read_text()
    _, send = smtp(monkeypatch, [MX])
    assert client.get(AUTH + "me", headers=local).status_code == 401
    assert client.post(AUTH + "reset-link", json=dict(token=old_link, new_password=NEW)).status_code == 400
    assert (
        client.post(
            AUTH + "reset-password", json=dict(email=EMAIL, email_code=old_otp, new_password=NEW)
        ).status_code
        == 400
    )
    assert client.post(AUTH + "forgot-password", json={"email": EMAIL}).status_code == 202
    send.assert_not_called()
    assert sign(client, email=EMAIL).json() == {"step": "verify"}
    h = headers(sign(client, email=EMAIL, email_code=otp(send)))
    assert client.get(AUTH + "me", headers=h).json()["workspaces"][0]["id"] == org
    assert client.get(AUTH + "me", headers=local).status_code == 401
    monkeypatch.setattr(settings, "AUTH_MAIL_MODE", "local")
    assert client.get(AUTH + "me", headers=h).status_code == 401
    assert sign(client, email=EMAIL).status_code == 403
    client.post(AUTH + "forgot-password", json={"email": EMAIL})
    assert client.post(AUTH + "reset-link", json=dict(token=old_link, new_password=NEW)).status_code == 400
    with db() as s:
        assert s.scalar(select(User)).email_channel == "smtp"


def test_cross_mode_verification_and_cooldown(workspace_client, monkeypatch):
    client, db = workspace_client
    client.post(AUTH + "register", json=dict(SIGNUP, email=EMAIL))
    code = mail.mailbox(EMAIL, "verify").read_text()
    token = link("verify")
    _, send = smtp(monkeypatch, [MX])
    assert sign(client, email=EMAIL, email_code=code).status_code == 400
    assert client.post(AUTH + "verify-link", json={"token": token}).status_code == 400
    assert sign(client, email=EMAIL).json() == {"step": "verify"}
    send.assert_called_once()
    assert "access_token" in sign(client, email=EMAIL, email_code=otp(send)).json()
    with db() as s:
        assert s.scalar(select(User)).email_channel == "smtp"


def test_cleanup_only_removes_abandoned_signups(workspace_client):
    client, db = workspace_client
    h, org, _ = register(client, "safe@example.com", "Keep")
    client.post(AUTH + "register", json=dict(SIGNUP, email=EMAIL))
    with db.begin() as s:
        row = s.scalar(select(User).where(User.email == EMAIL))
        row.pending_until = utc_now() - timedelta(seconds=1)
        s.add(User(full_name="Legacy", email="legacy@example.com", password_hash="stub"))
    assert sign(client, email=EMAIL).status_code == 401
    with db() as s:
        controls.cleanup(s)
        assert set(s.scalars(select(User.email))) == {"safe@example.com", "legacy@example.com"}
        assert not s.scalar(select(MailCode))
    assert client.get(AUTH + "me", headers=h).json()["workspaces"][0]["id"] == org
    assert client.post(AUTH + "register", json=dict(SIGNUP, email=EMAIL)).status_code == 201
    with db.begin() as s:
        s.scalar(select(User).where(User.email == EMAIL)).pending_until = utc_now() - timedelta(days=1)
    client.post(AUTH + "register", json=dict(SIGNUP, email=EMAIL, organization_name="Second"))
    with db() as s:
        assert s.scalar(select(User).where(User.email == EMAIL)).pending_workspace == "Second"


def test_migration_preserves_existing_accounts(monkeypatch):
    path = Path(__file__).parents[1] / "alembic/versions/6a2bf71ec908_email_provenance.py"
    migration = runpy.run_path(str(path))
    with create_engine("sqlite://").begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email_verified_at DATETIME)"))
        conn.execute(text("CREATE TABLE auth_mail_codes (user_id INTEGER)"))
        conn.execute(text("INSERT INTO users VALUES (1,'2026-12-30'),(2,NULL)"))
        monkeypatch.setitem(
            migration["upgrade"].__globals__, "op", Operations(MigrationContext.configure(conn))
        )
        migration["upgrade"]()
        assert conn.execute(text("SELECT id, email_channel, pending_until FROM users ORDER BY id")).all() == [
            (1, None, None),
            (2, None, None),
        ]
        with pytest.raises(RuntimeError):
            migration["downgrade"]()


def test_gmail_diagnostic_no_delivery_or_secret_leak(monkeypatch):
    server = MagicMock()
    monkeypatch.setattr(run_gmail.smtplib, "SMTP", server)
    run_gmail.check_sender("user@example.com", "fake-password")
    server.assert_called_once_with("smtp.gmail.com", 587, timeout=12)
    connection = server.return_value.__enter__.return_value
    assert [c[0] for c in connection.method_calls] == ["starttls", "login"]
    connection.login.side_effect = smtplib.SMTPAuthenticationError(535, b"private detail")
    with pytest.raises(SystemExit) as err:
        run_gmail.check_sender("user@example.com", "fake-password")
    assert "private" not in str(err.value) and "fake-password" not in str(err.value)


def test_local_upgrade_gates_backup_and_checks_revision(monkeypatch, tmp_path):
    import upgrade_7_2 as tool

    revision = tool.BEFORE
    monkeypatch.setattr(tool, "local_revision", lambda engine: revision)
    calls = []

    def run(cmd, **kwargs):
        nonlocal revision
        calls.append(cmd)
        if cmd[0] == "mysqldump":
            assert "--no-defaults" in cmd and "-p" in cmd and cmd[-1] == "arthora_dev"
            if len(calls) > 1:
                Path(cmd[-2].split("=", 1)[1]).write_text("-- simulated backup")
        else:
            assert cmd[-2:] == ["upgrade", tool.AFTER]
            revision = tool.AFTER
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(tool.subprocess, "run", run)
    with pytest.raises(SystemExit, match="Backup failed"):
        tool.upgrade(None, tmp_path)
    assert len(calls) == 1
    tool.upgrade(None, tmp_path)
    tool.upgrade(None, tmp_path)
    assert len(calls) == 3 and revision == tool.AFTER
    revision = "unknown"
    with pytest.raises(SystemExit, match="Expected"):
        tool.upgrade(None, tmp_path)
    assert len(calls) == 3


def test_repeat_signup_resends_only_with_original_password(workspace_client, monkeypatch, caplog):
    client, db = workspace_client
    _, send = smtp(monkeypatch, [MX] * 5)
    caplog.set_level("INFO")
    signup = dict(SIGNUP, email=EMAIL)
    first = client.post(AUTH + "register", json=signup)
    original_code = otp(send)
    assert first.status_code == 201 and send.call_count == 1
    assert client.post(AUTH + "register", json=signup).json() == first.json()
    assert send.call_count == 1
    with db.begin() as s:
        s.scalar(select(MailCode)).expires_at = utc_now() - timedelta(seconds=1)
    wrong = client.post(AUTH + "register", json=dict(signup, password=NEW))
    assert wrong.status_code == 201 and wrong.json() == first.json() and send.call_count == 1
    client.cookies.clear()
    again = client.post(AUTH + "register", json=dict(signup, organization_name="Different"))
    assert again.status_code == 201 and again.json() == first.json()
    assert send.call_count == 2
    fresh = otp(send)
    assert fresh != original_code and fresh not in caplog.text and EMAIL not in caplog.text
    with db() as s:
        assert s.scalar(select(User)).pending_workspace == SIGNUP["organization_name"]
        assert not s.scalar(select(Organization)) and not s.scalar(select(AuthSession))
    assert sign(client, email=EMAIL, email_code=original_code).status_code == 400
    body = send.call_args.args[0].get_body(preferencelist=("plain",)).get_content()
    token = body.split("#arthora-verify=")[1].split()[0]
    assert client.post(AUTH + "verify-link", json={"token": token}).status_code == 204
    with db() as s:
        assert len(s.scalars(select(Organization)).all()) == 1
    assert "SMTP accepted" in caplog.text and "cooldown" in caplog.text


def test_verified_repeat_registration_sends_nothing(workspace_client, monkeypatch):
    client, db = workspace_client
    _, send = smtp(monkeypatch, [MX, MX])
    payload = dict(SIGNUP, email=EMAIL)
    first = client.post(AUTH + "register", json=payload)
    assert "access_token" in sign(client, email=EMAIL, email_code=otp(send)).json()
    send.reset_mock()
    second = client.post(AUTH + "register", json=payload)
    assert second.json() == first.json() and second.status_code == 201
    send.assert_not_called()
    with db() as s:
        assert len(s.scalars(select(User)).all()) == 1 and not s.scalar(select(MailCode))


def test_mail_trace_redacts_rejection_and_avoids_duplicate_on_quit(workspace_client, monkeypatch, caplog):
    caplog.set_level("INFO")
    smtp_mock = MagicMock()
    monkeypatch.setattr(settings, "AUTH_MAIL_MODE", "smtp")
    monkeypatch.setattr(settings, "SMTP_FROM", "test@example.com")
    monkeypatch.setattr(mail.smtplib, "SMTP", smtp_mock)
    connection = smtp_mock.return_value
    send = connection.__enter__.return_value.send_message
    send.side_effect = smtplib.SMTPRecipientsRefused({EMAIL: (550, b"private rejection")})
    mail.deliver(EMAIL, "verify", "12345678", 1)
    assert "status 550" in caplog.text and send.call_count == 1
    assert all(raw not in caplog.text for raw in (EMAIL, "12345678", "private rejection"))
    send.reset_mock()
    send.side_effect = None
    connection.__exit__.side_effect = smtplib.SMTPServerDisconnected("private detail")
    mail.deliver(EMAIL, "verify", "12345678", 1)
    assert "SMTP accepted verify" in caplog.text and send.call_count == 1
    assert "private detail" not in caplog.text
