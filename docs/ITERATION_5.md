# Iteration 5 · Payment risk

## Local update on Windows

Stop the API. From the original project folder, check for uncommitted changes
before switching branches. If the branch already exists, use
`git switch feature/iteration-5-6` followed by `git pull --ff-only`.

```powershell
Set-Location "$HOME\Projects\working-capital-engine"
git status --short
git fetch origin
git switch --track origin/feature/iteration-5-6
```

If the local database is already on `c518af09e326`, restart the API and
frontend. Iterations 5.2 through 5.6 have no migrations. For older local schemas, continue
with the backup and migration steps below.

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
& $python -m alembic current
if ($LASTEXITCODE -ne 0) { throw "Check the local connection" }
& $python -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Check the migration output" }
& $python -m alembic current
& $python -m uvicorn app.main:app --reload
```

Expect `c518af09e326 (head)`. The new migration adds `risk_models` and
`risk_predictions` after `b5a15e04d701`. It leaves the ledger unchanged.
Downgrade is blocked once saved history exists. No new packages are required
on a working 4.5 installation. In a second PowerShell terminal run

```powershell
Set-Location "$HOME\Projects\working-capital-engine\frontend"
npm run dev
```

Open the local Vite address. Use [the test walkthrough](TEST_DATA.md#iteration-5).

## If Run analysis fails

Start in the same backend PowerShell session used for the API. Stop the API
with Ctrl+C, then run the read-only check.

```powershell
Set-Location "$HOME\Projects\working-capital-engine\backend"
.\.venv\Scripts\python.exe check_risk_setup.py
```

- Verify the API target is the expected local database. Resolve any mismatch
  with the migration target before upgrading.
- If the revision is `b5a15e04d701` and both risk tables are missing, use
  the backup and migration steps above. Stay on the recovery branch.
  The API supports unsaved previews on 4.5. The daily worker requires the
  completed migration.
- If only one table exists, or Alembic already reports `c518af09e326` while
  a table is missing, check the connection and migration history. Do not
  drop tables, reset the database or mark migrations complete manually.
- If both tables are readable, restart both servers and try again. For a
  remaining HTTP 500, inspect the exception type and final error line in
  the API terminal. Remove credentials, SQL parameters and private records
  before sharing diagnostic information.

## What happens on a run

The workspace GET endpoint previews estimates. The POST endpoint saves a
version and the first prediction for each eligible invoice. Both are at
`/api/v1/workspaces/{org_id}/risk-intelligence`. Viewers can preview.
After a writable member starts analysis, record changes refresh the results.
An unchanged set of dated receipts reuses the same numeric parameters.
The model key includes the algorithm version and normalized training inputs.
A corrected history produces a different key. The demo uses synthetic history
and never writes to the registry.

The first eligible saved analysis after updating creates a `delay-v3` model.
Previous models and first predictions stay in the database. No manual delay
is needed to estimate risk. A delay entered in Decision Lab is a scenario.

The workspace reserves roughly the latest fifth by issue date for testing.
It needs at least 30 dated receipts, 15 settled before the cutoff, both
late and on-time examples, at least three validation cases and three final
test cases. Tied dates stay together. Invalid or incomplete records are
counted separately. Undated pending payments keep their scheduled dates.

1. At each issue date, compute customer history using only earlier receipts.
   Ignore case and extra spaces in names. Use amount, payment terms, history
   size, late rate and mean delay as features.
2. Compare methods in up to three successive periods before the final test.
   Each fit uses only payments received before that period. Where both
   groups are large and varied enough, reserve later training examples for
   sigmoid calibration. Customer histories can update between invoices.
3. Compare customer late rate with a rate adjusted towards the business
   average, logistic regression and eligible calibrated predictions. To
   influence the forecast a candidate must win a majority of periods and
   improve paired error by more than one estimated standard error. This is
   a selection rule, not a significance test. Blend the winner with customer
   history, giving smaller gains less weight. Keep customer history if there are
   fewer than two usable periods, fewer than ten comparisons or only one
   outcome type. New customers use the business rate as their baseline.
4. Estimate days late separately. Compare a customer average adjusted
   towards the business average, the business mean and eligible ridge
   regression. The two adjusted customer estimates give the business
   average the weight of four prior observations. With fewer than six late
   cases or two usable periods, use the business mean. Cap estimates at 90 days.
5. Freeze the method and parameters before scoring later issues. The
   **Prediction quality** panel shows the final errors and groups predicted
   probabilities into 20 percentage point bands to compare with actual late
   rates. A small group gives limited evidence.

## Offline validation

Run from `backend` in PowerShell. The first command uses fictional invoices.
For the second, replace the path and dates with those for your local file.
The full QA seed produces a compatible `payments_reference.csv`.

```powershell
.\.venv\Scripts\python.exe validate_risk.py --benchmark
.\.venv\Scripts\python.exe validate_risk.py --csv "$HOME\Arthora-QA\payments_reference.csv" --cutoff 2026-08-20 --as-of 2026-12-29
```

The benchmark averages 100 fictional histories equally (seeds 2000–2099,
360 invoices each, starting 1 January 2024). The final test starts on
1 October 2024 and covers 8,600 invoices. The command prints current scores
and baselines. The 5.3 figures below came from a separate run on the same inputs.

| Error, lower is better | 5.3 | 5.4 | Simple estimate |
| --- | ---: | ---: | ---: |
| Mean squared probability error (Brier) | 0.19911 | 0.19590 | 0.19585 from customer history |
| Mean absolute error on late receipts | 4.32 days | 4.18 days | 4.48 days from the business mean |

Customer history alone narrowly led on probabilities. These fictional
results do not establish performance for real businesses.

Only use authorized histories. Keep exports outside the repository and use
consistent customer aliases. The command reads UTF-8 CSV locally and prints
aggregate results. It does not access the database. Required column names are
`id,source_name,issued_date,due_date,amount,received_date,status`. Use unique
integer IDs, positive amounts and YYYY-MM-DD dates. Use `received` with a
final receipt date or `pending` with a blank receipt date. Include unpaid
invoices. Cancelled rows and issues after the snapshot are excluded.

Choose a cutoff before inspecting results. The test covers invoices issued
from that day through the snapshot (`--as-of`). Later receipts count as
unpaid at the snapshot. The report scores settled invoices and separately
includes known overdue unpaid invoices in probability error. It leaves
unresolved outcomes out of scoring. Check both scores for settlement bias.

For standalone experiments, `python train_delay_model.py` still writes a
local joblib artifact. Workspace inference uses database JSON. Never load
an untrusted joblib file.

## Planning a budget

Open **Insights → Budget planner**. Choose a receipt scenario, amount, first
due date, frequency and cash to keep aside. The same preview appears when
adding or editing a planned bill. Select **Continue to budget form** to fill
in the amount, date and schedule. Review the name, category and priority,
then save. The scenario and reserve are planning inputs only.

- **If customers pay late** uses each scored invoice’s estimated arrival
  if late, even when its individual probability is low. Unscored receipts
  keep their scheduled dates. The 7, 15 and 90 day tests shift all pending
  receipts. With pending receipts and no predictions the preview starts
  with 15 days. Use **On schedule** for comparison.
- The chart compares closing balances at event dates. The horizontal
  spacing is by event. Receipts precede bills on the same date. A recovery
  is the first non-negative closing balance after a shortfall. A later
  shortfall can occur. Expand the dates to check each one.
- For each date from the first proposed payment, subtract the reserve
  from cash after existing commitments and divide by the number of proposed
  payments due so far. The lowest result, rounded down to paise and
  floored at zero, is the limit per bill. An edit removes the old bill
  before adding the proposed amount. Monthly dates retain the original
  day when possible and otherwise use the last day of the month.
- A suggested later start requires enough remaining cash for the full
  proposal and reserve through the rest of the recorded schedule. For a
  series this is conservative. Earlier shortfalls still need attention.
  Unrecorded spending, nonpayment and intra-day timing can change the result.

## Cash scenarios and monitoring

One thousand seeded paths use outstanding amounts, current account balances
and scheduled dates. Simulated late days are gamma-distributed with shape 4
and capped at 90. A later scheduled date absorbs delay already allowed for.
Overdue dated payments are treated as late and can arrive no earlier than
tomorrow. Receipts precede bills within a day. Each horizon includes today
through its end date. The chart shows the daily median and the 10th and 90th
percentiles. The funding gap is the 90th percentile of peak shortages over
whole paths. These simulations assume independent delays and eventual payment.
They cannot estimate defaults or shared shocks.

Monitoring compares first saved predictions across versions with later final
receipts. Same-day and backdated outcomes are excluded. Changing invoice terms
invalidates the previous comparison. Reversing a receipt removes it from
scoring. For still-open payments predicted on or before the due date, the
panel shows a second probability score including them once overdue.
Delay duration is scored only after settlement. A review message appears after at least 20 scored outcomes if the
customer baseline has lower error. Unsettled invoices can bias both historical
and observed results. Representative real-world validation remains outstanding.

## Optional scheduled runs

From the backend virtual environment, use the numeric workspace ID from the
authenticated workspace or the QA manifest. Replace `3` with your own ID.

```powershell
python run_risk_job.py --org-id 3
python run_risk_job.py --org-id 3 --daily-at 08:00
```

The first command runs once. The second runs immediately and then daily at
08:00 India time while the process stays open. Use Ctrl+C to stop. This is
an operator command with database access. It skips inactive and public demo
workspaces by rejecting their IDs. No schedule is enabled by default.

## Overlapping delays

The combined panel covers the full schedule. The 7, 30 and 60-day chart
has its own date range. A missing receipt affects cash from its scheduled
date until the day before it is collected. Money received on a bill's due
date is available for that bill.

- **Best case** uses the existing schedule, including any existing shortfall.
- **Expected** averages the peak shortage of each independent simulation.
  It includes runs with zero shortage. The overlap rate counts runs in which
  at least two scored receipts were missing together, even if all bills were
  covered. Unscored invoices keep their scheduled dates in these simulations.
- **Shared shock** compares a hypothetical common late-payment draw with
  independent draws. Each invoice retains its marginal late probability.
  Durations use the same sampled lengths. No customer correlations are
  estimated from history. A higher overlap rate can coexist with a lower
  chance of shortage if customers are also on time together more often.
- **Key pair** checks the two largest receipts still missing at each bill
  under a 15-day delay. This finds the largest shortage during an overlap
  without enumerating every pair. The panel then replays just that pair.
  It appears when an overlap causes a shortfall and there are more than two
  pending invoices. With two invoices use **All +15 days**.
- **Estimated delays** moves scored receipts to their estimated date if
  late, respecting any later scheduled dates. It appears when at least
  two payments move. This assumes all those delays occur together.
- **All +15 days** and **All +90 days** move all pending receipts from
  their scheduled dates, including unscored receipts. The worst tested
  value is the largest peak across the displayed stress cases. Permanent
  defaults and changes to future business activity are outside this test.

For each bill the planner protects the amount covered on the original
schedule and keeps the peak shortage within its original value. It asks
only for amounts needed at a deadline, drawing first from receipts whose
delayed arrival is furthest away. Those rupees stay available longest.
An advance expires when the rest of its invoice arrives. The sum requested
can exceed the peak gap if separate shortages occur at different times.

A second plan tries the nearest arrivals first. Both schedules are replayed
to verify the closing balance and remaining peak. Identical plans appear
once. The smallest early total wins. Ties favour fewer customer names,
then fewer requests among the plans compared. This assumes agreement,
partial payments, unchanged bill dates and no costs. No messages are sent.
For up to 100 receipts with delays of up to 90 days, Decision Lab can also
compare eligible bill extensions. The preview leaves manual work intact.
