# Iteration 7.1 · Email links and local inbox

For the current branch, follow [Iteration 7.2](ITERATION_7_2.md) first.
The following upgrade instructions apply only to 7.1.

Already on Iteration 7 with `f71ac02e86bd (head)`? You can keep the same
database, accounts, passwords and dependencies. If you are still on 6.x,
follow the [Iteration 7 backup and migration steps](ITERATION_7.md#back-up-and-migrate-arthora_dev)
on this branch before starting the server.

## Windows update

Stop both servers with Ctrl+C. In your current backend PowerShell window
the database environment variables from Iteration 7 will remain available.

```powershell
Set-Location "$HOME\Projects\working-capital-engine"
git status --short
git fetch origin
git switch --track origin/feature/iteration-7-1
```

Save any outstanding edits before switching. If the branch already exists
locally, use `git switch feature/iteration-7-1` and `git pull --ff-only` instead.
Check that the backend points to local MySQL before restarting.

```powershell
Set-Location "$HOME\Projects\working-capital-engine\backend"
$env:APP_ENV = "development"
$env:AUTH_MAIL_MODE = "local"
$env:AUTH_APP_URL = "http://localhost:5173"
.\.venv\Scripts\python.exe -c "from app.core.config import settings as s; print(s.DB_HOST, s.DB_PORT, s.DB_NAME, s.DB_USER)"
```

Expect `127.0.0.1 3306 arthora_dev arthora_dev`. If it differs, restore the
[local environment settings](ITERATION_7.md#back-up-and-migrate-arthora_dev)
before proceeding. In the backend terminal run

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In the frontend terminal run

```powershell
Set-Location "$HOME\Projects\working-capital-engine\frontend"
npm run dev
```

## Open the local inbox once

1. Visit http://localhost:5173 and open the business workspace. A verified
   account signs in normally. Use **Forgot password?** with your existing
   QA address to generate a message without changing the password. You can
   also create a disposable account to test verification.
2. In **File Explorer**, paste this path into the address bar after the
   first message arrives.

   ```text
   %USERPROFILE%\Projects\working-capital-engine\backend\.auth-local\inbox.html
   ```

3. Open it in the same browser profile as Arthora and bookmark it. The
   local file refreshes every 12 seconds. Press Ctrl+R to refresh sooner.
   The newest message per address and type is shown for up to 10 minutes.
   Local mode does not contact an email provider. Keep the file private
   because it contains test links and codes for all accounts on this installation.
4. Click **Verify your email** in the message or enter the eight digits
   on the original page. Both methods use the same challenge. Completing
   either invalidates the other. The verification link confirms your address,
   then you sign in. No password or session is included in the email.
5. For a reset, click **Reset your password** and enter the new password
   twice. Supply an authenticator or unused recovery code if 2FA is enabled.
   Opening the link alone leaves the password unchanged.

The old `read_local_mail.py` commands and QA loader still work. Used codes
are removed on successful verification or reset. Email code suggestions
depend on browser and OS support. Pasting an eight-digit code with spaces or
a hyphen is supported. Local file delivery relies on the account running the
backend having write access to `backend/.auth-local`. Never serve that folder
over HTTP or share its contents. Its `key` file is required by existing 2FA
enrollments. Keep it when upgrading.

## Acceptance checks

| Try this | Expected result |
| --- | --- |
| Register an unused QA address | A link and code appear in the local inbox. Resend counts down for 60 seconds. |
| Use the verification link in another browser profile | The link requests the original browser. Use the code on the original page instead. |
| Reopen a consumed link or use an older email after a resend | Access is refused. Codes and links expire after ten minutes. |
| Sign in twice in the same browser and then in a private window | First sign-in and the private window generate notices. Repeat sign-in in a recognized browser does not. |
| Request a reset and abandon it | The current password remains valid. |
| Complete a reset with 2FA enabled | Missing or invalid second factors are rejected. Success revokes all sessions and sends a confirmation. |
| Change password from Profile | A password confirmation appears and all sessions end. |

If a verification link opens on a different port, check that `AUTH_APP_URL`
matches the actual frontend address exactly. Use the same hostname throughout.
If the inbox is missing, check local mode, request a **new** message on 7.1
and confirm the address matches the stored account. Recovery responses do
not reveal whether an account exists.

## Configure real email

Use a mailbox you control and a sender authorized by your provider. Fictional
`example.com` QA addresses are for local mode. Set the following privately
on the API server. Never put credentials in frontend variables or Git.

| Setting | Value |
| --- | --- |
| `AUTH_MAIL_MODE` | `smtp` |
| `AUTH_APP_URL` | Exact trusted frontend origin, e.g. `https://app.example.com`, without a path |
| `SMTP_HOST`, `SMTP_PORT` | Server supporting STARTTLS, default port 587 |
| `SMTP_FROM` | Authorized sender address |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | Both when authentication is required |
| `AUTH_SECRET_KEY` | Stable private Fernet key shared by all API workers |
| `APP_ENV`, `DB_SSL` | Hosted environments require `staging` or `production`, HTTPS and database TLS |

Keep the same key for existing users. Configure the frontend and API under
the same origin with `/api` proxied to FastAPI. When testing SMTP locally,
remove any shell override setting `AUTH_MAIL_MODE=local` before restarting.
SMTP mode never writes to the local inbox. Do not enable email link tracking
that rewrites or removes URL fragments. Confirm real delivery and check
sender authentication and the spam folder with a controlled mailbox before rollout.

Messages include HTML and plain text. Transient SMTP failures are retried
after 2 and 8 seconds, up to three attempts in all. Permanent failures are
logged without the message or credentials. Retries run inside the API process
and do not survive a restart. Monitor the backend logs and request a new code
after the cooldown if delivery fails. Schedule `python cleanup_auth.py` in
the backend environment for expired data. Recognition uses a 90-day
HTTP-only browser cookie and the browser/OS label solely for notifications.
Clearing cookies, changing browsers or using private browsing can trigger
a new notice. Recognition never replaces a login or a second factor.

## Automated checks

From the backend directory run

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_auth_mail.py tests/test_auth_security.py
```

The tests use SQLite and simulated SMTP. They do not need provider credentials.
