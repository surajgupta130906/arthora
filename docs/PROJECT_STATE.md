# Development checkpoint

## Scope and timing
See REQUIREMENTS.md. Preferred completion as early as feasible, with 31 December
2026 as a target and a one-week buffer. No requirements are removed for the date.
College alignment is deferred. No production deployment has been changed.

## Iteration 7.2 · Real inbox verification

Branch `feature/iteration-7-2` separates local and SMTP verification, checks
mail domains and creates new workspaces after confirmation. Install updated
Python dependencies and migrate from `f71ac02e86bd` to `6a2bf71ec908`.
[Windows backup, Gmail launcher and local QA](ITERATION_7_2.md)

## Iteration 7.1 · Email links and local inbox

Branch `feature/iteration-7-1` adds verification and password reset links,
a self-refreshing local inbox, resend countdown, browser and password
notifications, and multipart SMTP delivery with bounded retries.
The Iteration 7 schema `f71ac02e86bd` and dependencies are unchanged.
[Windows setup, inbox and SMTP checks](ITERATION_7_1.md)

## Iteration 7 · Account security

Branch `feature/iteration-7` introduces email verification before private
workspace access, password recovery, optional authenticator 2FA with recovery
codes, session controls, rate limits and recent security activity. Upgrade
Python requirements and migrate to `f71ac02e86bd` before signing in.
[Windows setup, local verification codes and testing](ITERATION_7.md)

## Iteration 6.4 · Scheduled Zoho checks

Branch `feature/iteration-6-4` adds opt-in, owner-managed read-only checks,
recent results and overdue warnings. Use the [local migration and worker guide](ITERATION_6_4.md).
The new revision `e8a40619cb72` follows `d604f8ab72c1`. Posting still requires
a fresh preview and explicit confirmation. Tests use simulated provider data.

## Iteration 6.3 · Zoho Books India connections

Branch `feature/iteration-6-3` adds multiple server-managed destinations,
owner-only account selection and optional automatic access renewal.
Preview and confirmation remain separate. The existing CSV and single-account
flows are supported. [Setup and offline tests](ITERATION_6_3.md)
require no new packages or database revisions from 6.2.

## Iteration 6.2 · Resolve statement conflicts and find receipts

Branch `feature/iteration-6-2` continues from 6.1 with no new packages or
schema changes. CSV previews compare previously recorded references with
the ledger. Writers can restore references or explicitly exclude conflicting
rows before another preview. History now supports search, source filters,
oldest/newest ordering, exclusions and a view of changed or unavailable entries.
[Local update and verification](TEST_DATA.md#iteration-62).

## Iteration 6.1 · Repeat imports and reconciliation history

Branch `feature/iteration-6-1` follows 6.0. [Setup and limits](ITERATION_6_1.md).
Named mappings and receipts use the existing workspace activity log.
The optional owner-only Zoho Books India adapter reads one configured
account on demand and rechecks the statement before confirmation.
Tests use simulated Zoho responses. No hosted changes or new database revision.

## Iteration 6 · Reports and statement reconciliation

Branch `feature/iteration-6` follows 5.6. [Update the local schema](ITERATION_6.md)
from `c518af09e326` to `d604f8ab72c1` for the statement reference table.

- Cash by account and date, category totals, ledger export, unpaid customer
  invoices and bills by age. CSV and print views follow the selected filters.
- Two file formats, column mapping, validation, account-specific duplicate
  checks, manual linking and optional balance comparison. Existing transaction
  import and settlement workflows remain available.
- [Manual checks](TEST_DATA.md#iteration-6) use fictional records.
  The public demo supports reports only. No hosting or provider changes.

## Iteration 5.6 · Interface feedback

Branch `feature/iteration-5-6` follows 5.5. No additional dependency, API,
database or deployment changes. The landing page uses subtle mouse movement
on the main action and feature cards. The workspace uses motion for search,
selections, menus, theme switching and loading. Reduced motion keeps the
same controls and static status messages. [Manual checks](TEST_DATA.md#iteration-56).

## Iteration 5.5 · Insights and budget planning

Branch `feature/iteration-5-5` follows 5.4. It uses the existing forecast,
risk and bill endpoints. No migration, package install or deployment change.

- Payment risk starts with the first gap, cash recovery, missing receipt
  and spending limit. The customer list shows risk, days late if delayed,
  invoice dates and additional cash needed for individual delays.
- Insights and planned bill forms share the same budget check. A proposal
  can include up to 12 months and a reserve. Earlier gaps remain visible.
  Neither changing a scenario nor transferring a draft writes to the ledger.
- [Calculation assumptions](ITERATION_5.md#planning-a-budget) and
  [local checklist](TEST_DATA.md#iteration-55). Results depend on complete,
  current records and eventual collection. Real-business validation is pending.

## Iteration 5.4 · Checking payment predictions

Branch `feature/iteration-5-4` builds on 5.3. No new migration or package
is required. The first writable analysis with enough history saves a
`delay-v3` model. Earlier versions and first predictions are preserved.

- Compare payment probabilities and delay lengths across up to three
  earlier periods. Reserve later invoices for a separate test.
- Show the chosen method, risk groups, observed late rates and comparison
  with customer history and average late days in **Prediction quality**.
- Track unpaid overdue invoices separately and show how including them
  changes probability error. Their final delays are still unknown.
- [Offline validation](ITERATION_5.md#offline-validation) on 100 fictional
  histories improved both errors over 5.3. Customer history alone still
  had slightly lower mean probability error. Real data validation is pending.

## Iteration 5.3 · Finding information

Branch `feature/iteration-5-3` follows Iteration 5.2. This interface update
keeps the existing API, database schema, prediction model and live site.

The demo and private workspace share a dashboard with clickable totals,
the next receipt and bill dates, forecast coverage, account balances and a
filterable cash timeline. Search opens records by ID so duplicate names
remain distinct. It reads the existing workspace lists on demand, searches
in the browser and discards results when closed. Large workspaces may need
server-side search later. The home screen uses an illustrative invoice
to show how a late receipt changes cash on payday.

### Quick checks

1. In the demo, switch between both themes. Choose a summary card, use a
   quick filter and go Back. Check forecast ranges and expense categories.
2. In a seeded workspace, search for Ganga with Ctrl+K and choose a result.
   Confirm the record ID and use Back to restore the earlier filters.
3. Filter the timeline to bills and open the supplier payment. Use Back and
   check that the bills filter is still selected.
4. Run Payment risk from the overview. Jump to each report, compare a
   scenario in Decision Lab and go Back. Check a draft after switching pages.

## Iteration 5.2 · Overlapping payment delays

Branch `feature/iteration-5-2` follows `feature/payment-risk-actions`.
Use the existing Iteration 5 schema `c518af09e326`. No new migrations,
packages, model retraining or live deployment are required.

Insights → Payment risk checks overlapping receipts, changes in coverage
for each bill and staged collections from multiple customers. The shared
shock comparison tests one assumption about dependence. The model still
predicts individual invoices. The demo and private workspaces both support
joint previews in Decision Lab. Back keeps the selected scenario. A new
workspace with two pending receipts can stress the schedule even before
it has enough history for statistical estimates.

See [assumptions and limits](ITERATION_5.md#overlapping-delays) and the
[local checks](TEST_DATA.md#iteration-52).

## Customer payment impact and Back

`feature/payment-risk-actions` builds on `fix/risk-analysis-recovery` with
no schema change. Payment risk ranks individual invoices by increase in
peak funding gap, then early collection needed, then likelihood of delay.
The estimate moves one receipt across the full schedule. The chart below
continues to simulate many receipts together over the selected horizon.

The delay estimate starts at the invoice due date and rounds to whole days.
A later expected date is respected. An overdue receipt is assumed to arrive
no earlier than tomorrow in the delayed scenario. Same-day receipts precede
bills. Early collection requests preserve the original bill coverage and
avoid increasing the original peak gap. Any existing gap still needs funding.
No customer is contacted and no bill or receipt is changed.

The workspace and demo retain up to 50 navigation steps in memory including
Insights tabs, filtered lists and Decision Lab previews. Back restores the
previous view and scroll position. Refreshing or changing workspaces clears
the trail. See the [walkthrough](TEST_DATA.md#customer-payment-impact).

## Iteration 5 checkpoint

Branch `feature/iteration-5` follows the monthly overrun fix `c7e6e3c`.
Migration `c518af09e326` adds private model and prediction tables. The
[Iteration 5 guide](ITERATION_5.md) covers the Windows upgrade, dated
evaluation, model reuse, scheduled scoring, monitoring and assumptions.
Earlier checkpoints describe the behavior on their original branches.

## Monthly budget overruns

Branch `fix/monthly-budget-overruns` follows `2433500` on schema
`b5a15e04d701`. No migration is needed. A manual expense above the amount
outstanding can match an open monthly budget in its category from the start
of the due month through the due date. The preview and confirmation use the
same rules. Count the entire linked payment as settled, keep the planned
amount and future schedule, and show the excess separately. Reversing an
instalment only reopens the budget if the remaining payments fall below plan.
One-time bills, historical entries, direct payments and receipts retain
their existing limits.

## Bill search and duplicate prevention

Branch `fix/bill-search-and-duplicates` follows `e918047` on the existing
`b5a15e04d701` schema. Restart both servers together. No migration is needed.
The matcher refreshes after workspace changes and explains ineligible rows.
Both lists support partial search and group identical bills for review by ID.
No existing records are removed or revalued.

Repeated active bills with the same normalized name, category, amount, date
and payment state are rejected on entry. Include a separate invoice reference
in the name for distinct obligations with otherwise identical details.
Manual schedule changes reject the full batch on collision. Automatic renewals
skip existing slots, record the dates in activity and continue with other months.

## Transaction matching fix

Branch `fix/transaction-matching` follows `967ae8b` and uses the same
`b5a15e04d701` schema. The API lists candidates for a specific unlinked
transaction. The user explicitly chooses one. The server locks and rechecks
both records, including the selected preview, before updating the outstanding
balance and audit history. No extra posting is created. The original cash
account, date, category and amount are preserved. The final receipt sets the
actual receipt date. A partial receipt keeps the payment pending. The usual
instalment reversal and whole-bill void controls apply to linked transactions.

## Iteration 4.5 checkpoint

Branch `feature/iteration-4-5` follows `d2fded3`. Run the migration from
`f63d128bd7a0` to `b5a15e04d701` before using this branch. Stop the API
first and back up local data. Downgrade is blocked when it would discard
history. Older branches and the hosted preview have different schemas.

- The combined planner minimises peak shortage over the allowed timing
  choices. Delayed collections may return to the original receipt date.
  Eligible bills may move to a scheduled receipt date within the extension.
  Moving cash in earlier or out later improves or preserves each day's cash.
  Applying every permitted shift establishes the minimum attainable gap.
  The planner removes redundant moves and replays the result. It does not
  minimise fees or the number of actions. No partial bill deferrals, borrowing
  or contract renegotiation costs are assumed. Locks apply within a scenario.
- Approvals re-run the scenario, check its snapshot, and store the selected
  recommendation with the actor, time, amounts and assumptions. Duplicate
  approvals for the same member and unchanged option are rejected. No cash
  is posted. Viewers can inspect activity and acknowledge their own alerts.
- Reversing a settlement preserves its posting key, reopens the parent and
  excludes the reversed row from active cash, analytics and reports.
  Historical matching requires an explicit equal-amount, same-direction
  transaction, with a matching receipt date for incoming payments. A posted
  bank adjustment stays separate. Reversed links still protect originals
  from deletion. Use cancellation for an obsolete reopened obligation.
- New monthly groups retain the due day and the next unissued month. Existing
  ungrouped monthly bills can be selected explicitly. All unpaid, this and
  following unpaid, and new-only scopes skip settled and cancelled records.
  Rolling is opt-in and fills through the eleventh following month when a
  writable workspace opens or reaches a new month. It skips past months,
  never recreates removed slots and stops issuing when switched off.
- In-app alerts refresh on changes, tab focus and approximately every minute
  while active. Read state is per user and condition, including the amount.
  Optional desktop delivery requires browser permission and an open session.
  The notification omits financial details. There is no external email or
  always-running background sender.
- The historical checkpoints below refer to their respective branch versions.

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
MySQL migration SQL generation was checked offline. Iteration 4.5 also passed the new operations suite on an isolated MySQL 8.4.13 server.
Hosted TiDB migrations, production authentication and deployed behavior remain unverified.
The frontend build currently reports a large bundle warning.

In Iteration 5.3, the fixed fictional CLI dataset produced a final probability error of 0.1832
for the selected classifier and 0.1747 for the simpler estimate. Lower is
better. The classifier won on validation and lost on the separate final
period. Its delay regressor averaged 4.91 days of absolute error on 47 late
receipts. These results do not validate performance for real businesses.

## Remaining work
1. Validate with permissioned, representative histories, including overdue
   and unpaid invoices, and operate the worker in the deployment environment.
2. Validate Zoho with a test organisation. Verify token renewal and workspace routing against the provider, then validate the scheduled worker against a controlled test account before rollout.
3. Validate SMTP delivery, key recovery, proxy limits and scheduled security cleanup in staging.
4. Run deployment and hosted integration tests; document
   setup, operating limits and recovery procedures.

Do not deploy or apply migrations to the existing hosted database without
reviewing the target and migration plan. Rotate exposed credentials from the
original tracked examples and remove them from the remote history as appropriate.
