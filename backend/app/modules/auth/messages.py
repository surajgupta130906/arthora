"""Render the same account message for the local inbox and multipart SMTP."""

from datetime import timedelta
from html import escape

from .security import utc_now

SUBJECTS = {
    "verify": "Verify your email",
    "reset": "Reset your password",
    "device": "Sign-in from a new browser",
    "password": "Your password changed",
}


def render(purpose, value, url=None):
    title = SUBJECTS[purpose]
    when = (utc_now() + timedelta(hours=5, minutes=30)).strftime("%d %b %Y, %H:%M IST")
    if url:
        detail = (
            "Open the link in the browser where you started, or enter the code there."
            if purpose == "verify"
            else "Choose a new password using this link or enter the code in Arthora."
        )
        note = "Use within 10 minutes. Never share the link or code. If you didn’t request this, ignore this email."
        plain = f"Use {value} to {title.lower()} in Arthora.\n{detail}\n{url}\n{note}"
        action = f'''<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"
          style="display:inline-block;padding:13px 21px;border-radius:9px;background:#2455cc;text-decoration:none;color:white;font-weight:700">{title}</a>
          <p style="font-size:12px;margin:22px 0 2px;color:#54657b">ONE-TIME CODE</p>
          <strong style="font-size:26px;letter-spacing:4px;color:#153873;user-select:all">{escape(value)}</strong>'''
    else:
        detail = (
            "A browser we didn’t recognize signed in to your account."
            if purpose == "device"
            else "Your password was updated. All active sessions have been signed out."
        )
        detail += f" {value} · {when}"
        note = (
            "If this wasn’t you, open Arthora directly, reset your password and review "
            "Profile → Account security. Never share verification or recovery codes."
        )
        plain = f"{title}\n{detail}\n{note}"
        action = ""
    html = f"""<div style="max-width:510px;margin:12px auto;padding:24px;border:1px solid #dce4ef;
       border-radius:16px;background:#ffffff;color:#132942;font:15px/1.55 Arial,sans-serif">
      <b style="letter-spacing:3px;font-size:13px;color:#2455cc">ARTHORA</b>
      <span style="color:#59718b;font-size:12px"> &nbsp; / &nbsp; Account security</span>
      <h2 style="margin:18px 0 8px;font-size:23px;line-height:1.2">{title}</h2>
      <p style="margin:12px 0 18px">{escape(detail)}</p>{action}
      <p style="color:#486078;font-size:13px;margin:20px 0 0;border-top:1px solid #e4ebf4;padding-top:14px">{escape(note)}</p>
    </div>"""
    return f"Arthora · {title}", plain, html
