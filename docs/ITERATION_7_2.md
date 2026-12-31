# Iteration 7.2 · Real inbox verification

This update adds a local Gmail launcher, mail domain checks, typo suggestions
and separate records for test and real email verification. It requires a
database upgrade from `f71ac02e86bd` to `6a2bf71ec908`. The existing live
deployment is a separate release.

## Update on Windows

Stop the frontend and API with Ctrl+C. Keep your existing backend PowerShell
session open to retain its database settings. Check for local edits before
switching and save any work first.

```powershell
Set-Location "$HOME\Projects\working-capital-engine"
git status --short
git fetch origin
git switch --track origin/feature/iteration-7-2
```

If that branch already exists locally, use `git switch feature/iteration-7-2`
and `git pull --ff-only`. Verify the current branch before installing.

```powershell
if ((git branch --show-current) -ne "feature/iteration-7-2") { throw "Check your branch" }
Set-Location "$HOME\Projects\working-capital-engine\backend"
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
& $python -m pip check
```

### Back up and upgrade

If your existing backend terminal already has the working `arthora_dev`
settings, skip to the upgrade command. To restore them in a fresh terminal
use the same local MySQL user as Iteration 7.

```powershell
$env:APP_ENV = "development"
$env:AUTH_MAIL_MODE = "local"
$env:AUTH_APP_URL = "http://localhost:5173"
$env:DB_HOST = "127.0.0.1"
$env:DB_PORT = "3306"
$env:DB_NAME = "arthora_dev"
$env:DB_USER = "arthora_dev"
$secret = Read-Host "Local MySQL password" -AsSecureString
$env:DB_PASSWORD = [System.Net.NetworkCredential]::new("", $secret).Password
```

Run the following in `backend` and enter the **MySQL password** at the
backup prompt. The helper requires the MySQL client tools on PATH.

```powershell
.\.venv\Scripts\python.exe upgrade_7_2.py
```

The helper accepts only `arthora_dev` as user `arthora_dev` on
`127.0.0.1:3306`. It checks the database and revision, creates a dated
dump in `$HOME\Arthora-Backups`, checks the exit status and nonempty file,
then runs Alembic and checks for `6a2bf71ec908`. It does nothing when already
upgraded. This backup check does not test a full restore.

The migration adds nullable verification and pending-registration fields and
an expiry index. Existing financial tables are untouched. Keep your previous
`backend/.auth-local/key` or configured `AUTH_SECRET_KEY` for 2FA. Request
fresh codes after the upgrade. Older codes and links are invalid. If MySQL
reports a partially completed upgrade, keep your backup and inspect the schema
before retrying. The downgrade guard protects verification and pending data.

## Option A · Send real mail with Gmail

Use a dedicated Gmail sender you control. The launcher uses Gmail SMTP with
STARTTLS on port 587. It needs an eligible Google account with
[2-Step Verification and an app password](https://support.google.com/accounts/answer/185833).
Create an app password labelled Arthora in
[Google Account settings](https://myaccount.google.com/apppasswords).
Some accounts do not offer app passwords. In that case, use the existing
[provider-neutral SMTP configuration](ITERATION_7_1.md#configure-real-email)
or continue in local mode. Keep your normal Google password and the app
password out of chat, source files, screenshots and shell commands.

From the same backend terminal run

```powershell
.\.venv\Scripts\python.exe run_gmail.py
```

1. Enter the sender address and the **Google app password** when prompted.
   The app password is hidden and retained in this process only.
2. The launcher checks the database revision and authenticates to Gmail
   before starting FastAPI on `127.0.0.1:8000`. The login check sends no
   message. Add `--check` to run that diagnostic alone.
3. In a second terminal start the frontend.

   ```powershell
   Set-Location "$HOME\Projects\working-capital-engine\frontend"
   npm run dev
   ```

4. Open http://localhost:5173. Select **Open business workspace → New business?
   Create an account**. Use a fresh real recipient address you control. Avoid
   fictional QA addresses. Only use this mode with permission to email the
   recipient. New account, reset, password change and new browser flows can
   all send real messages.
5. Check the recipient inbox and spam folder. Use the eight digits in Arthora
   or open the verification link in the browser profile where you started.
   Verify **Profile → Account security** shows **Email verified**.
6. Ctrl+C stops the launcher. Start it again for later SMTP sessions. No local
   fallback occurs on delivery failure. Check the backend log for a delivery
   failure, wait for the cooldown and resend. Revoke the app password when
   testing is over.

The launcher is for local testing only. Hosted SMTP requires separate
deployment settings, a stable encryption key, database TLS and a trusted
public HTTPS origin. A sender login or successful SMTP submission alone
does not establish inbox delivery.

### If a verification email is missing

Registration returns the same response for new and existing addresses to protect
account privacy. A 201 response alone does not confirm mail delivery. If you
already registered, use **Back to sign in** with the original password. For an
unfinished signup, a repeat request with that password can send another code
after the 60-second cooldown. It preserves the original name and workspace.

Check the backend terminal for **Arthora mail** messages in development.

- **Signup skipped** means no email was requested. Try signing in or use the
  password recovery option in the original mail mode.
- **Cooldown** means the previous email is still current. Wait until the
  timer ends and request one new code.
- **Starting verify via local** means the development inbox is active. Use
  the Gmail launcher for SMTP delivery.
- **SMTP accepted verify** means the mail server accepted the message. Check
  the exact recipient address, spam folder and any bounce in the sender inbox.
- **SMTP attempt failed** includes the error class and numeric status when
  available. Share only those details for support. Never share a code or app password.

## Option B · Continue using your QA account

In the backend terminal run

```powershell
$env:APP_ENV = "development"
$env:AUTH_MAIL_MODE = "local"
$env:AUTH_APP_URL = "http://localhost:5173"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Use the same frontend command. The [local inbox](ITERATION_7_1.md#open-the-local-inbox-once)
and QA loader still work offline. Profile labels this as local test verification.

## Rules and acceptance checks

- New registrations check address syntax and a pinned disposable-domain
  blocklist, including subdomains. The list is heuristic and should be updated
  regularly. Suggestions never change a typed address without confirmation.
- SMTP registrations check mail routes using DNS. Null MX or a nonexistent
  domain is rejected. A public A or AAAA fallback can be accepted when MX
  records are absent. If the local DNS check times out or has no responding
  nameserver, Arthora logs a warning and lets the configured SMTP relay
  attempt delivery. The account stays pending until the recipient supplies
  a valid code or uses the verification link. No local inbox fallback occurs.
- A new registration creates its workspace on successful verification.
  After seven days an unfinished signup expires. The next successful
  registration or `python cleanup_auth.py` clears expired 7.2 signups without
  memberships, sessions or factors. Schedule that command regularly on a
  server. Older accounts and existing workspaces are excluded.
- 7.1 did not record how an account was verified. Its verification counts
  only locally. In SMTP mode, sign in with the existing password and verify
  the real address again. The existing workspace ID is preserved. A local
  reset code, old link or local session cannot supply that proof.
- SMTP accounts cannot use the local inbox for recovery or sign-in. Recovery
  stays in the account's original channel until upgraded. Prior 2FA settings
  still apply. A fictional `@example.com` QA account should stay local.
- Test with a deliberate typo such as `owner@gmial.com` and check the correction
  before submitting. Try a temporary email domain and verify the form rejects
  it. Confirm that using the real verification link invalidates its code.
  Check the correct workspace, balance and sign-in history after logging in.

Run the isolated backend tests without real credentials from `backend` with

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_registration.py tests/test_auth_mail.py tests/test_auth_security.py
```
