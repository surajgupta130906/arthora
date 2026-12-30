# Iteration 6 · Reports and statement reconciliation

## Local update on Windows

Stop the local API and frontend with Ctrl+C. Use the original repository.
These instructions assume an existing working Iteration 5.6 installation.

```powershell
Set-Location "$HOME\Projects\working-capital-engine"
git status --short
```

If the command lists local changes, save them in a commit or stash before
switching. For a first checkout run

```powershell
git fetch origin
git switch --track origin/feature/iteration-6
git branch --show-current
```

If the local branch already exists, use `git switch feature/iteration-6`
and `git pull --ff-only`. Check that the active branch is `feature/iteration-6`.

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
& $python -m alembic current
if ($LASTEXITCODE -ne 0) { throw "Check the local connection" }
& $python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Check the migration output" }
& $python -m alembic current
```

Expect `d604f8ab72c1 (head)`. From `c518af09e326`, this adds only
`statement_links`. The migration leaves existing ledger entries, balances
and predictions unchanged. Alembic skips migrations already applied.
Downgrade is blocked once links exist to preserve duplicate protection.

In the same terminal start the API

```powershell
& $python -m uvicorn app.main:app --reload
```

In a second PowerShell terminal start Vite

```powershell
Set-Location "$HOME\Projects\working-capital-engine\frontend"
npm run dev
```

Open the Vite address, sign in and select **Reports & imports**.
[Try the sample in a test workspace](TEST_DATA.md#iteration-6).

## Reading the reports

The cash report uses an inclusive period ending no later than today.
All accounts includes inactive accounts for historical reporting. Accounts
opened after the start add their opening balance separately. Closing cash
equals opening cash plus those balances, plus receipts, minus spending,
plus signed corrections. Voided movements and reversals are excluded.
Outstanding shows today's unpaid amounts after partial payments, regardless
of the cash report dates. Filter **To collect** and **To pay** independently
of the cash report. Select a row to open the corresponding record.

## Statement rules

- Use one active INR account per UTF-8 comma-separated file, up to 1,000
  data rows and 1 MB. Select signed amounts or separate debit and credit
  columns. A debit means money out. A credit means money in. Use one
  nonzero side. Enter dates as DD/MM/YYYY or YYYY-MM-DD within the account
  history. Quote grouped numbers such as `"1,23,456.78"`.
- Required columns are date, stable unique reference and amount(s). Check
  the suggested mapping. Blank categories become Uncategorised.
- Preview sends the CSV to the server for validation. The app does not
  save the file. Confirm saves transactions, hashed reference links and
  an activity entry together. Use consistent references across exports.
- A matching date, direction and amount is a suggestion. Link an existing
  payment only when it represents the same movement. Otherwise choose
  **Separate transaction**. To apply a new entry to an unpaid bill or
  invoice, use the existing matching workflow in Transactions.
- References ignore case and surrounding spaces within an account.
  A repeated reference inside one file blocks import. A previously linked
  reference with the same date and signed amount is skipped. Changes to
  descriptions or categories do not overwrite existing entries. A changed
  amount, date or removed entry requires investigation before importing.
- The optional balance comparison uses today's account balance including
  later movements, even if the CSV covers an older period. The application
  does not adjust the balance to fit the file.
- Only writers can preview or confirm statements. The original fixed-format
  CSV import remains available separately. Its past imports have no stored
  statement references. Review potential matches carefully on first use.
- These file connectors do not request bank credentials or initiate live sync.
