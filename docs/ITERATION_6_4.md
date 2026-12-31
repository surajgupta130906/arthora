# Iteration 6.4 · Scheduled Zoho checks

Checks are off by default. Owners can schedule read-only comparisons of
Zoho Books India against Arthora for each configured destination. The worker
records counts only. Posting requires the existing preview and confirmation.

## Windows setup from 6.3

Stop the servers and save any local edits. In PowerShell use your existing repository.

```powershell
Set-Location "$HOME\Projects\working-capital-engine"
git status --short
git fetch origin
git switch --track origin/feature/iteration-6-4
```

If the branch exists locally, use `git switch feature/iteration-6-4` and
`git pull --ff-only`. The following checks use isolated SQLite and simulated
Zoho responses. They work before migration, without a Zoho account.

```powershell
Set-Location "$HOME\Projects\working-capital-engine\backend"
.\.venv\Scripts\python.exe -m pytest -q tests/test_zoho_monitor.py
```

## Local migration

The previous revision is `d604f8ab72c1`. Revision `e8a40619cb72` creates
`zoho_schedules` with an index on the next check time. Existing transactions,
references and cash balances are unchanged. Only monitoring requires the
new table. Use the following for the local development database only.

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
if ($LASTEXITCODE -ne 0 -or ($revision -join " ") -notmatch "^(d604f8ab72c1|e8a40619cb72)\b") {
    throw "Expected the 6.3 or 6.4 local schema. Check the current revision before upgrading."
}
& $python -m alembic upgrade e8a40619cb72
if ($LASTEXITCODE -ne 0) { throw "Check the migration output" }
& $python -m alembic current
```


Expect `e8a40619cb72 (head)`. Downgrade refuses to drop a populated schedule
table. Do not run the local commands against the hosted database.

## Run the API, app and worker

Start the API in that same backend terminal.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Start the frontend in a second terminal.

```powershell
Set-Location "$HOME\Projects\working-capital-engine\frontend"
npm run dev
```

Use the [6.3 connection setup](ITERATION_6_3.md#server-setup-for-controlled-testing)
for an authorised Zoho Books India test account. Use the same backend settings
and provider mappings for the worker and API. If using per-terminal environment
variables, repeat the local DB setup in the worker terminal. Verify the worker
target before starting it. The worker polls once a minute until Ctrl+C.

```powershell
Set-Location "$HOME\Projects\working-capital-engine\backend"
$python = ".\.venv\Scripts\python.exe"
& $python -c "from app.core.config import settings as s; assert (s.DB_HOST, s.DB_PORT, s.DB_NAME, s.DB_USER) == ('127.0.0.1', 3306, 'arthora_dev', 'arthora_dev'), 'Check the worker target'"
if ($LASTEXITCODE -ne 0) { throw "Check the local settings" }
& $python run_zoho_checks.py --watch
```

Without `--watch` the command processes due accounts once and exits.
Use `--org-id 5` to restrict a run to workspace 5, substituting your actual
workspace ID. The worker prints summary counts. An empty results object
means no schedules were due. Closing the terminal stops automatic checks.
Manual **Check now** uses the API and works with the worker stopped.

## Check the workflow

1. In a fictional workspace open **Reports & imports → Import statement →
   Zoho Books India**. Choose a linked account as its owner. Without a
   connection you will see setup guidance. CSV remains independent.
2. Choose **Every 6 hours**, **Last 7 days** and **Save schedule**. The first
   check is due immediately. **Refresh status** reads stored results without
   contacting Zoho. The page also refreshes every minute while visible.
3. Inspect the latest counts for new entries, possible matches, conflicts
   and known entries. An empty range is a successful check with zero counts.
   Verify that balances, transactions and import history have not changed.
4. Choose **Use these dates for preview** and **Preview Zoho entries** to
   fetch the current statement. Resolve matches and verify the projected
   balance before confirming. **Check now** again to count known references.
5. Open **Recent checks**. Change frequency to **Off** and select **Pause checks**.
   The last five check summaries remain visible. Pausing or changing settings
   invalidates an in-flight result. Pausing does not undo a confirmed import.

## Operating limits

- Choose hourly, every six hours or daily. Checks cover today or the last
  7, 14 or 30 calendar days in India, limited by account opening. These
  rolling windows can miss older or late-entered records. Preview older
  periods manually after a prolonged outage.
- A check schedules the next one from completion. Transient failures retry
  after 15 minutes, then double up to the selected interval. Access and
  unsupported-range failures wait for the selected interval. An overdue
  warning appears after three minutes. Check the worker, its database
  settings and provider credentials. A crashed check can be reclaimed
  after three minutes.
- A removed connection, inactive destination, revoked owner or changed
  organisation/bank mapping pauses a schedule when the worker detects it.
  Check the mapping and re-enable it explicitly. No token or raw statement
  is saved in the schedule. Historical counts are snapshots, not an inbox.
- Test a real provider connection and use a supervised worker before any
  hosted rollout. No worker, deployment or live connection is provisioned
  by checking out the branch.
