# Iteration 7 · Account security

For the current browser inbox, email links and SMTP settings, see
[Iteration 7.1](ITERATION_7_1.md). There is no further migration from 7 to 7.1.

Upgrading from 6.x requires a database upgrade. It preserves your financial records,
workspace memberships and passwords. Previously unverified accounts must verify
on their next sign-in. The public fictional demo remains separate. Private
workspaces still use revocable 12-hour bearer sessions.

## Update on Windows

Stop the API and frontend. Save local edits before switching branches. If
`git status` lists changes, inspect them with `git diff` before continuing.

```powershell
Set-Location "$HOME\Projects\working-capital-engine"
git status --short
git fetch origin
git switch --track origin/feature/iteration-7
```

If you already have the local branch, use `git switch feature/iteration-7`
and `git pull --ff-only`. Install the updated Python requirements including
`pyotp` and `qrcode`. Keep your existing private environment files.

```powershell
Set-Location "$HOME\Projects\working-capital-engine\backend"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
$env:APP_ENV = "development"
$env:AUTH_MAIL_MODE = "local"
```

## Back up and migrate arthora_dev

Revision `f71ac02e86bd` follows `e8a40619cb72`. This guide accepts 6.3 or
6.4 and applies any intermediate revision. Keep these commands local.

Back up the local database outside the repository. This uses the MySQL client
password prompt and writes the SQL file directly, preserving the encoding.

```powershell
$folder = Join-Path $HOME "Arthora-Backups"
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$file = Join-Path $folder ("arthora_dev-" + (Get-Date -Format "yyyyMMdd-HHmmss") + ".sql")
mysqldump --no-defaults -h 127.0.0.1 -P 3306 -u arthora_dev -p --single-transaction --no-tablespaces --set-gtid-purged=OFF --result-file="$file" arthora_dev
if ($LASTEXITCODE -ne 0 -or !(Test-Path $file) -or (Get-Item $file).Length -eq 0) { throw "Backup failed" }
Get-Item $file
```

Continue only after the backup succeeds. Use the same local settings for
the API and migrations. These environment variables last for this shell.

```powershell
Set-Location "$HOME\Projects\working-capital-engine\backend"
$env:MIGRATION_TARGET = "local"
$env:DB_HOST = "127.0.0.1"
$env:DB_PORT = "3306"
$env:DB_USER = "arthora_dev"
$env:DB_NAME = "arthora_dev"
$secret = Read-Host "Local MySQL password" -AsSecureString
$env:DB_PASSWORD = [System.Net.NetworkCredential]::new("", $secret).Password
$env:MIGRATION_DB_HOST = $env:DB_HOST
$env:MIGRATION_DB_PORT = $env:DB_PORT
$env:MIGRATION_DB_USER = $env:DB_USER
$env:MIGRATION_DB_NAME = $env:DB_NAME
$env:MIGRATION_DB_PASSWORD = $env:DB_PASSWORD
$python = ".\.venv\Scripts\python.exe"
& $python -c "from app.core.config import settings as a; from app.core.migration_config import migration_settings as m; assert all((x.DB_HOST, int(x.DB_PORT), x.DB_NAME, x.DB_USER) == ('127.0.0.1', 3306, 'arthora_dev', 'arthora_dev') for x in (a,m)), 'Wrong database target'"
if ($LASTEXITCODE -ne 0) { throw "Stop and check the local settings" }
$revision = & $python -m alembic current
if ($LASTEXITCODE -ne 0 -or ($revision -join " ") -notmatch "^(d604f8ab72c1|e8a40619cb72|f71ac02e86bd)\b") {
    throw "Expected the 6.3, 6.4 or 7 local schema. Check the current revision before upgrading."
}
& $python -m alembic upgrade f71ac02e86bd
if ($LASTEXITCODE -ne 0) { throw "Check the migration output" }
& $python -m alembic current
```

Expect `f71ac02e86bd (head)`. The downgrade guard protects populated
security tables. Keep a private copy of the matching key with your backup
once using 2FA. Restoring an older application can remove verification
enforcement, so do not start the old API against the upgraded database.

## Sign in locally

Start the API in the same terminal as the migration.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In a second terminal start the frontend. Use `npm ci` first if dependencies
are missing.

```powershell
Set-Location "$HOME\Projects\working-capital-engine\frontend"
npm run dev
```

Open http://localhost:5173. Sign in using your **existing** local QA account
or register a new one. When the page asks for a code, open a third PowerShell
terminal and use the exact address you entered, including any QA suffix.

```powershell
Set-Location "$HOME\Projects\working-capital-engine\backend"
$email = Read-Host "Arthora account email"
.\.venv\Scripts\python.exe read_local_mail.py verify $email
```

Enter the eight digits in Arthora, including leading zeros. Local mode writes
to the private development mailbox on this machine. No email account is
needed. Codes expire in 10 minutes, stop working after five wrong attempts
and can be resent once a minute. The server enforces single use. Iteration 7.1 also clears used local codes.

For **Forgot password**, first request a reset through the page, then run
this command from the same third terminal for that account.

```powershell
.\.venv\Scripts\python.exe read_local_mail.py reset $email
```

Keep `backend/.auth-local` private. It is excluded from Git and Docker.
The file named `key` protects local authenticator secrets when no explicit
key is configured. Losing it breaks enrolled authenticators. Never share
this folder, the QR code, email codes, passwords or recovery codes.

## Test with a disposable account

1. Register with a new address. Try one incorrect verification code. Check
   that no workspace opens until you enter the correct code.
2. Sign in again in a private window. Open **Profile → Account security**
   in the first window and refresh. Sign out the other session. It should
   lose access on the next request, focus check or periodic session check.
3. Set up an authenticator using the QR code or manual key. Confirm with
   the current six digits. Save all eight recovery codes privately before
   closing the panel. A code used to enable 2FA cannot immediately be reused.
4. Sign out. Check that a password alone cannot open the workspace. Sign
   in with one recovery code. Confirm the remaining count drops to seven
   and the used code fails on the next sign-in.
5. Test password change and forgotten-password recovery. Both revoke all
   sessions. With 2FA enabled both require a fresh authenticator or recovery
   code. Check that the old password fails and review recent activity.
6. Check that existing balances, bills, reports and forecasts still match.
   To generate a separate verified QA workspace, follow [TEST_DATA.md](TEST_DATA.md).

Run automated security checks in the backend folder. These use SQLite and
simulated email delivery.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_auth_security.py
```

## Deployment checks still required

- Use HTTPS, explicit `APP_ENV=staging` or `production`, database TLS
  (`DB_SSL=true` and the appropriate CA), `AUTH_MAIL_MODE=smtp` and a trusted
  HTTPS `AUTH_APP_URL`. Local
  delivery is only for an isolated development machine.
- Set a stable private Fernet `AUTH_SECRET_KEY` shared by all workers in the
  secret manager. Generate it once with `Fernet.generate_key()` from
  `cryptography.fernet`. Back it up securely. Changing it requires migrating
  enrolled secrets and invalidates outstanding codes.
- Configure `SMTP_HOST`, `SMTP_FROM`, `SMTP_PORT` (default 587 with STARTTLS)
  and, for authenticated submission, `SMTP_USERNAME` and `SMTP_PASSWORD`.
  Test real delivery, resend and failure monitoring in staging. Delivery
  runs in a background task without a durable retry queue.
- Verify the migration against a restored MySQL copy and check the intended
  TiDB target separately. Confirm trusted proxy settings so unrelated users
  do not share a source limit. Limits use fixed ten-minute windows with 60
  requests per source per operation, 4 per email for each of registration
  and recovery requests, and 10 per identity for each of login, reset and
  sensitive settings. Each login step counts as a request.
- Schedule `python cleanup_auth.py` from the backend directory with the
  correct database settings. It removes expired sessions, codes, pending
  setups and counters, plus events older than 90 days. The profile shows
  the 20 latest events. Expiry checks also run independently of cleanup.
