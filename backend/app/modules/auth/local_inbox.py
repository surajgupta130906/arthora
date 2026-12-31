"""A file-only inbox. No HTTP route reads developer mail or the private key."""

import os
import tempfile
from datetime import datetime
from html import escape
from threading import Lock
from time import time

from .security import token_digest

_lock = Lock()


def write(path, content):
    # Replace atomically so a refresh can't show an unfinished code or a partial page.
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
        os.replace(name, path)
    finally:
        try:
            os.unlink(name)
        except FileNotFoundError:
            pass


def refresh(folder):
    now = time()
    cards = []
    for file in folder.glob("*.card"):
        try:
            modified = file.stat().st_mtime
            if now - modified >= 600:
                file.unlink(missing_ok=True)
            else:
                cards.append((modified, file.read_text(encoding="utf-8")))
        except FileNotFoundError:
            continue
    body = "".join(content for _, content in sorted(cards, reverse=True))
    write(
        folder / "inbox.html",
        """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta http-equiv="refresh" content="12">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>Arthora | Local inbox</title>
<style>body{font:15px/1.5 system-ui;margin:0;background:#edf3fa;color:#193453}
main{max-width:560px;margin:36px auto;padding:0 16px}h1{margin:0;font-size:28px}
small{color:#136858;font-weight:700;letter-spacing:1px}
article{margin:25px 0;overflow-wrap:anywhere}article header{display:flex;justify-content:space-between;gap:10px;font-size:13px}
a:focus{outline:3px solid #149279;outline-offset:3px}time{flex-shrink:0}p{color:#455f7d}
@media print{body{display:none}}</style></head><body><main><small>ARTHORA &nbsp; / &nbsp; DEVELOPMENT ONLY</small>
<h1>Local inbox</h1><p>Latest message per account and type, newest first. Refreshes every 12 seconds.
Keep this page private.</p>"""
        + body
        + """
<p id="empty" hidden>No recent messages. Request a code in Arthora and refresh this page.</p>
</main><script>
for (const card of document.querySelectorAll("article")) {
  if (Date.now() >= Number(card.dataset.until)) card.remove();
}
document.querySelector("#empty").hidden = !!document.querySelector("article");
</script></body></html>""",
    )


def store(folder, email, purpose, code, html):
    with _lock:
        folder.mkdir(mode=0o700, exist_ok=True)
        base = folder / (token_digest(email) + "-" + purpose)
        if code:
            write(base.with_suffix(".txt"), code)
        stamp = datetime.now().strftime("%H:%M:%S")
        write(
            base.with_suffix(".card"),
            f'<article data-until="{int(time() * 1000) + 600000}">'
            f"<header><b>{escape(email)}</b><time>{stamp}</time></header>{html}</article>",
        )
        refresh(folder)


def discard(folder, email, purpose, code):
    with _lock:
        base = folder / (token_digest(email) + "-" + purpose)
        path = base.with_suffix(".txt")
        if path.exists() and path.read_text().strip() == code:
            path.unlink(missing_ok=True)
            base.with_suffix(".card").unlink(missing_ok=True)
            refresh(folder)
