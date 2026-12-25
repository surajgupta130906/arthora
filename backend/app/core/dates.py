"""Business date used by the INR workspaces and public demo."""
from datetime import date, datetime
from zoneinfo import ZoneInfo


def business_today() -> date:
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()
