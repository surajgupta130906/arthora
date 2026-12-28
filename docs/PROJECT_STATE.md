# Development checkpoint

## Scope and timing
See REQUIREMENTS.md. Preferred completion as early as feasible, with 31 December
2026 as a target and a one-week buffer. No requirements are removed for the date.
College alignment is deferred. No production deployment has been changed.

## Business insights checkpoint

Branch `feature/actionable-insights` follows `0979f30`. The migration head
stays at `f63d128bd7a0`. Both views use a read-only insights endpoint with
the same business date, scoped to the selected workspace or fictional demo.

- The comparison period ends the day before the selected range starts.
  Each range includes today. Expense flags use the historical median and
  median absolute deviation for the same category. Adjustments and voided
  postings stay out of cash flow.
- Receivables use the remaining balance. Customer history groups fully
  received payments by exact source name. Overdue status follows the due
  date even if a later receipt is expected.
- The risk view uses the existing on-demand model and simulation. Estimates
  refresh after record changes. Demo calculations use synthetic history.
  Transaction and customer links preserve each other’s filters.

## Current balance checkpoint

Branch `feature/current-balance-adjustments` follows `cf90959`. Alembic
remains at `f63d128bd7a0`. No hosted database changes are required.

- Adjustments use the existing transaction ledger. The reserved posting key
  prefix `adj:` followed by 32 UUID digits distinguishes corrections from
  settlement UUIDs and ordinary entries. Display names never determine type.
- Before saving, the API locks the selected account and its current postings,
  checks the expected balance, and records only the difference. A stale
  balance or reused key cannot silently apply a second change.
- Cash accounts, forecasts and risk calculations include corrections. Income,
  spending charts, budget reports and suggested categories exclude them.
  The before and after amounts and optional reason stay in the ledger.

## Custom categories checkpoint

Branch `feature/custom-categories` builds on Iteration 4 commit `d222d02`.
Migration `f63d128bd7a0` follows `a31c9572b4de` and creates only
`workspace_categories`. Follow the local upgrade instructions below.
Existing budgets and transactions remain intact. Downgrading drops the
saved names table, including names that have never been used.

Explicitly saved names persist across devices and record deletion. The
selector also suggests existing categories from bills, transactions and CSV
imports. Income and expense lists are separate. Only workspace members can
read suggestions, and viewers cannot create names. The demo stays read-only.

## Iteration 4 checkpoint

Branch `feature/iteration-4-budget-and-decisions` builds on the navigation
fix at `fe81bb5`. It uses the same database revision as Iteration 3.
The December 25 handoff prioritised budget variance, payment order and
shortage mitigation. The independent product and ML requirements remain in force.

- Both demo and authenticated workspaces support a calendar-month budget report.
  Budget is the full value of non-cancelled bills due during the month. Spent is
  active cash outflows dated in that month. Unpaid is the remaining balance
  on those bills. Category labels ignore case and extra whitespace. The CSV
  contains all categories even when the screen shows only overruns.
- Decision Lab considers receipts before bills on the same date, then critical,
  high, normal and optional priority. Dates come first. Overdue items enter
  the schedule today. The order shows which bills lack funding.
- Each option changes the timing of one item. Collection requests split a
  delayed receipt into amounts needed on successive shortage dates, keeping
  the rest on the delayed date. No request precedes the planned arrival.
  Bill alternatives move an eligible optional or normal bill to the first
  receipt after the shortage, within the chosen 0–30 day extension from
  the due date. High, critical, overdue and partly paid bills stay fixed.
- The engine compares up to 12 largest eligible items per strategy. It returns
  a best tested alternative per strategy only if it reduces the peak or
  delays an equal peak without increasing a protected bill's unfunded amount.
  It assumes agreement, no fees and eventual collection. Each option is
  hypothetical. The user must confirm and enter any real changes separately.
  Combinations across several bills, contract rules and global optimisation
  remain future work. This calculation uses schedule rules, separate from ML.
- Earlier fixes preserve navigation state, reconcile current account balances
  and let users void a whole linked bill while retaining its original entries.
  The budget and decision views also refresh after ledger changes.

## Iteration 3 checkpoint

Branch `feature/iteration-3-settlements` builds on Iteration 2. The earlier
development and production branches remain separate. The new Alembic revision
is `a31c9572b4de`, following `91ba5082c733`.

Stop the local API before upgrading. Check that both runtime and migration
settings point to the local development database. From the backend directory,
with the virtual environment active, run the following in PowerShell.

```powershell
$env:MIGRATION_TARGET = "local"
$env:MIGRATION_DB_HOST = "127.0.0.1"
$env:MIGRATION_DB_PORT = "3306"
$env:MIGRATION_DB_NAME = "arthora_dev"
$env:MIGRATION_DB_USER = "arthora_dev"
$secret = Read-Host "Local MySQL password" -AsSecureString
$env:MIGRATION_DB_PASSWORD = [System.Net.NetworkCredential]::new("", $secret).Password
$env:DB_HOST = $env:MIGRATION_DB_HOST
$env:DB_PORT = $env:MIGRATION_DB_PORT
$env:DB_NAME = $env:MIGRATION_DB_NAME
$env:DB_USER = $env:MIGRATION_DB_USER
$env:DB_PASSWORD = $env:MIGRATION_DB_PASSWORD
python -m alembic current
python -m alembic upgrade head
if ($LASTEXITCODE -eq 0) { python -m uvicorn app.main:app --reload }
```

Keep a local database backup before upgrading. MySQL schema changes can commit
individually. The migration leaves historical paid and received records alone.
Reverting the schema is blocked while linked postings exist.

- Pay and Receive create one account transaction per instalment. The remaining
  amount drives forecasts, scenarios and dashboard commitments. Unique request
  keys and prior-balance checks guard against retries. Settled transactions and
  their source records are locked against direct edits and deletion.
- New monthly bills support 2–12 stored occurrences. Short months use their
  final day and retain the original anchor for later months. Each bill is
  independent. Historical recurring flags do not trigger extra copies.
- Search and date controls use one focus indicator per field.
- See TEST_DATA.md for the browser checks. Tests use SQLite. Migration SQL
  was generated for MySQL, but a Windows MySQL run remains to be verified.

## Implemented locally
- Recovered the tracked GitHub snapshot into a local Git repository. This is not
  the original Git history. Sanitized password values in environment examples.
- Registration, login, revocable bearer sessions and membership-based access.
- Scoped account, transaction, expected-payment and budget CRUD.
- Atomic CSV transaction import with duplicate and ownership checks.
- Isolated public demo flag and migration.
- Payment history dates, Pandas spending analytics and anomaly flags.
- Time-split payment classifier and delay regressor, evaluation and baseline
  fallback, synthetic training CLI and Monte Carlo liquidity estimation.
- Demo risk panel and authenticated workspace record forms and risk analysis.
- Tests for forecast logic, model features, isolation, import and login.

## Verification
Run `cd backend && python -m pytest -q` with the project virtual environment.
Run `cd frontend && npm ci && npm run build`.
MySQL migration SQL generation was checked offline. Live MySQL/TiDB migrations,
production authentication and deployed end-to-end behavior remain unverified.
The frontend build currently reports a large bundle warning.

Synthetic holdout evaluation: classifier Brier 0.179, customer baseline 0.175.
The baseline was selected for this run. This is development evidence and does
not establish real-world predictive performance. The holdout also informs
model selection, so an independent final test set is still needed.

## Remaining work
1. Extend whole-bill voids with an audit trail, individual corrections and historical matching.
2. Add series-wide changes, rolling recurrence and horizon-specific summary totals.
3. Extend the monthly budget CSV and on-screen flags with report filters, alert delivery and deduplication.
4. Extend the payment comparisons to combined actions, individually locked dates and explicit approval history.
5. Add durable model training/version registry, calibration, independent testing,
   scheduled inference, monitoring and representative data validation.
6. Complete accounting connectors with secure credential handling.
7. Harden authentication, rate limiting, session cleanup and production security.
8. Run MySQL integration, browser end-to-end and deployment tests; document
   setup, operating limits and recovery procedures.

Do not deploy or apply migrations to the existing hosted database without
reviewing the target and migration plan. Rotate exposed credentials from the
original tracked examples and remove them from the remote history as appropriate.
