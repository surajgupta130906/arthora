"""Run Arthora on loopback using an interactive Gmail sender. No secrets on disk."""

import argparse
import os
import smtplib
import ssl
import sys
from getpass import getpass

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError


def sender_address(raw):
    try:
        return validate_email(raw.strip(), check_deliverability=False, allow_smtputf8=False).ascii_email
    except EmailNotValidError:
        raise SystemExit("Enter the full Gmail or Google Workspace sender address.") from None


def check_sender(sender, password):
    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=12) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(sender, password)
    except smtplib.SMTPAuthenticationError:
        raise SystemExit("Gmail declined the login. Check the sender and Google app password.") from None
    except (OSError, smtplib.SMTPException, ValueError):
        raise SystemExit("Gmail STARTTLS connection failed. Check internet access and port 587.") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check database and Gmail login, then exit without sending mail."
    )
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise SystemExit("Run this in an interactive terminal. Do not pipe in credentials.")
    os.environ.update(APP_ENV="development", AUTH_MAIL_MODE="local", AUTH_APP_URL="http://localhost:5173")
    from app.core.config import settings
    from app.database.engine import engine

    if (settings.DB_HOST, settings.DB_PORT, settings.DB_NAME) != ("127.0.0.1", 3306, "arthora_dev"):
        raise SystemExit(
            "This launcher only supports arthora_dev on 127.0.0.1 port 3306. Check backend settings."
        )
    try:
        with engine.connect() as conn:
            revision = conn.scalar(text("SELECT version_num FROM alembic_version"))
    except SQLAlchemyError:
        raise SystemExit(
            "Cannot confirm the local schema. Check your local MySQL settings and migrations."
        ) from None
    if revision != "6a2bf71ec908":
        raise SystemExit("Apply the Iteration 7.2 migration to arthora_dev first.")

    sender = sender_address(input("Gmail sender address: "))
    password = getpass("Google app password (hidden): ").replace(" ", "")
    if len(password) != 16 or not password.isascii():
        raise SystemExit("Use a 16-character Google app password, never your normal password.")
    check_sender(sender, password)
    print("Gmail accepted the sender login. No message has been sent.")
    if args.check:
        return
    import uvicorn
    from app.main import app
    from pydantic import SecretStr

    # Single process, no reload. Do not pass credentials in argv or to child processes.
    settings.SMTP_HOST = "smtp.gmail.com"
    settings.SMTP_PORT = 587
    settings.SMTP_FROM = settings.SMTP_USERNAME = sender
    settings.SMTP_PASSWORD = SecretStr(password)
    settings.AUTH_MAIL_MODE = "smtp"
    print("Real email enabled for this run. Open http://localhost:5173 in your browser.")
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
