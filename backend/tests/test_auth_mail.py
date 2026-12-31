import re
import smtplib
from datetime import timedelta
from unittest.mock import MagicMock

import pyotp
import pytest
from app.core.config import Settings
from app.modules.auth import mail
from app.modules.auth.models import AuthSession, MailCode, User
from app.modules.auth.security import utc_now
from cryptography.fernet import Fernet
from sqlalchemy import select

from .test_auth_security import AUTH, EMAIL, NEW, PASSWORD, SIGNUP, sign
from .test_workspaces import register, workspace_client


def inbox():
    return (mail.LOCAL / "inbox.html").read_text(encoding="utf-8")


def link(purpose):
    return re.search(rf'http://localhost:5173/#arthora-{purpose}=([^"]+)', inbox())[1]


def test_link_requires_original_browser_and_never_returns_session(workspace_client):
    c, factory = workspace_client
    r = c.post(AUTH + "register", json=SIGNUP, headers={"host": "untrusted.invalid"})
    assert r.headers["x-arthora-mail"] == "local"
    assert "untrusted.invalid" not in inbox() and EMAIL in inbox()
    assert "Verify your email" in inbox()
    token = link("verify")
    assert token not in r.text and EMAIL not in token
    # A second browser has no verification marker.
    c.cookies.clear()
    data = {"token": token}
    assert c.post(AUTH + "verify-link", json=data).status_code == 400
    assert c.post(AUTH + "reset-link", json={**data, "new_password": NEW}).status_code == 400
    assert sign(c).json() == {"step": "verify"}
    assert c.post(AUTH + "verify-link", json={"token": token[1:]}).status_code == 400
    valid = c.post(AUTH + "verify-link", json=data)
    assert valid.status_code == 204 and not valid.content
    assert c.post(AUTH + "verify-link", json=data).status_code == 400
    with factory() as db:
        assert db.scalar(select(User)).email_verified_at
        assert not db.scalar(select(AuthSession)) and not db.scalar(select(MailCode))
    assert token not in inbox() and not mail.mailbox(EMAIL, "verify").exists()
    assert "access_token" in sign(c).json()


def test_code_and_link_share_expiry_and_revocation(workspace_client):
    c, factory = workspace_client
    c.post(AUTH + "register", json=SIGNUP)
    original = link("verify")
    with factory.begin() as db:
        db.scalar(select(MailCode)).expires_at = utc_now() - timedelta(seconds=1)
    assert c.post(AUTH + "verify-link", json={"token": original}).status_code == 400
    assert sign(c).json() == {"step": "verify"}
    new = link("verify")
    assert original != new and original not in inbox()
    assert c.post(AUTH + "verify-link", json={"token": original}).status_code == 400
    code = mail.mailbox(EMAIL, "verify").read_text()
    assert sign(c, email_code=code).status_code == 200
    assert c.post(AUTH + "verify-link", json={"token": new}).status_code == 400
    c.post(AUTH + "forgot-password", json={"email": EMAIL})
    token = link("reset")
    code = mail.mailbox(EMAIL, "reset").read_text()
    assert (
        c.post(AUTH + "reset-password", json=dict(email=EMAIL, email_code=code, new_password=NEW)).status_code
        == 204
    )
    assert c.post(AUTH + "reset-link", json=dict(token=token, new_password=PASSWORD)).status_code == 400


def test_reset_link_preserves_mfa_and_revokes_sessions(workspace_client):
    c, _ = workspace_client
    h, _, _ = register(c, EMAIL, "Owner")
    seed = c.post(AUTH + "factor/setup", headers=h, json={"password": PASSWORD}).json()["secret"]
    codes = c.post(
        AUTH + "factor/enable", headers=h, json=dict(password=PASSWORD, factor_code=pyotp.TOTP(seed).now())
    ).json()["codes"]
    c.post(AUTH + "forgot-password", json={"email": EMAIL})
    token = link("reset")
    otp = mail.mailbox(EMAIL, "reset").read_text()
    c.cookies.clear()
    data = dict(token=token, new_password=NEW)
    assert c.post(AUTH + "reset-link", json=data).status_code == 400
    assert c.post(AUTH + "reset-link", json=dict(data, factor_code=codes[0])).status_code == 204
    assert "Your password changed" in inbox() and token not in inbox()
    assert c.get(AUTH + "me", headers=h).status_code == 401
    assert c.post(AUTH + "reset-link", json=dict(data, factor_code=codes[1])).status_code == 400
    assert (
        c.post(
            AUTH + "reset-password",
            json=dict(email=EMAIL, email_code=otp, new_password=PASSWORD, factor_code=codes[1]),
        ).status_code
        == 400
    )
    assert sign(c, password=NEW).json() == {"step": "factor"}
    assert sign(c, password=NEW, factor_code=codes[0]).status_code == 400
    assert "access_token" in sign(c, password=NEW, factor_code=codes[1]).json()


def test_browser_notices_and_change_confirmation(workspace_client, monkeypatch):
    c, _ = workspace_client
    send = MagicMock(wraps=mail.deliver)
    monkeypatch.setattr(mail, "deliver", send)
    h, _, _ = register(c, EMAIL, "Owner")
    assert "Sign-in from a new browser" in inbox()
    send.reset_mock()
    assert "access_token" in sign(c).json()
    send.assert_not_called()
    c.cookies.clear()
    assert sign(c, password=NEW).status_code == 401
    send.assert_not_called()
    sign(c)
    assert send.call_count == 1 and send.call_args.args[1] == "device"
    assert (
        c.post(
            AUTH + "change-password", headers=h, json=dict(password=PASSWORD, new_password=NEW)
        ).status_code
        == 204
    )
    assert "Your password changed" in inbox()
    assert PASSWORD not in inbox() and NEW not in inbox()


def test_smtp_retry_and_redaction(workspace_client, monkeypatch, caplog):
    c, _ = workspace_client
    smtp = MagicMock()
    connect = MagicMock(side_effect=[smtplib.SMTPResponseException(451, b"private"), TimeoutError(), smtp])
    sleep = MagicMock()
    monkeypatch.setattr(mail.smtplib, "SMTP", connect)
    monkeypatch.setattr(mail, "time", MagicMock(sleep=sleep))
    monkeypatch.setattr("app.modules.auth.domains.check_route", lambda email: None)
    monkeypatch.setattr(mail.settings, "AUTH_MAIL_MODE", "smtp")
    monkeypatch.setattr(mail.settings, "SMTP_FROM", "test@example.com")
    result = c.post(AUTH + "register", json=SIGNUP)
    assert "x-arthora-mail" not in result.headers
    assert connect.call_count == 3 and [a.args[0] for a in sleep.call_args_list] == [2, 8]
    msg = smtp.__enter__.return_value.send_message.call_args.args[0]
    assert msg.is_multipart() and "#arthora-verify=" in msg.get_body(preferencelist=("html",)).get_content()
    assert not (mail.LOCAL / "inbox.html").exists()
    connect.reset_mock()
    connect.side_effect = smtplib.SMTPAuthenticationError(535, b"private")
    r = c.post(AUTH + "forgot-password", json={"email": EMAIL})
    assert r.status_code == 202 and connect.call_count == 1
    assert "private" not in caplog.text and EMAIL not in caplog.text
    connect.reset_mock()
    connect.side_effect = TimeoutError()
    mail.deliver(EMAIL, "device", "Chrome")
    assert connect.call_count == 3


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "https://example.org/other",
        "https://a@example.org",
        "https://example.org?q=1",
        "http://localhost:5173",
    ],
)
def test_hosted_url_is_restricted(url):
    with pytest.raises(ValueError, match="AUTH_APP_URL"):
        Settings(
            APP_ENV="staging",
            DB_SSL=True,
            AUTH_SECRET_KEY=Fernet.generate_key().decode(),
            AUTH_MAIL_MODE="smtp",
            SMTP_HOST="smtp.example.org",
            SMTP_FROM="test@example.org",
            AUTH_APP_URL=url,
        )
