# Arthora

Independent SME cash-flow and working-capital intelligence platform.

The current local development checkpoint is documented in
[docs/PROJECT_STATE.md](docs/PROJECT_STATE.md). Full scope is in
[docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

## Iteration 7.2 · Real inbox verification

Branch `feature/iteration-7-2` separates local and SMTP verification, checks
mail domains and creates new workspaces after confirmation. Install updated
Python dependencies and migrate from `f71ac02e86bd` to `6a2bf71ec908`.
[Windows backup, Gmail launcher and local QA](docs/ITERATION_7_2.md)

## Iteration 7.1 · Email links and local inbox

Branch `feature/iteration-7-1` adds verification and password reset links,
a self-refreshing local inbox, resend countdown, browser and password
notifications, and multipart SMTP delivery with bounded retries.
The Iteration 7 schema `f71ac02e86bd` and dependencies are unchanged.
[Windows setup, inbox and SMTP checks](docs/ITERATION_7_1.md)

## Iteration 7 · Account security

Branch `feature/iteration-7` introduces email verification before private
workspace access, password recovery, optional authenticator 2FA with recovery
codes, session controls, rate limits and recent security activity. Upgrade
Python requirements and migrate to `f71ac02e86bd` before signing in.
[Windows setup, local verification codes and testing](docs/ITERATION_7.md)

## Iteration 6.4 · Scheduled Zoho checks

Branch `feature/iteration-6-4` adds opt-in, owner-managed read-only checks,
recent results and overdue warnings. Use the [local migration and worker guide](docs/ITERATION_6_4.md).
The new revision `e8a40619cb72` follows `d604f8ab72c1`. Posting still requires
a fresh preview and explicit confirmation. Tests use simulated provider data.

## Iteration 6.3 · Zoho Books India connections

Branch `feature/iteration-6-3` adds multiple server-managed destinations,
owner-only account selection and optional automatic access renewal.
Preview and confirmation remain separate. The existing CSV and single-account
flows are supported. [Setup and offline tests](docs/ITERATION_6_3.md)
require no new packages or database revisions from 6.2.

## Iteration 6.2 · Resolve statement conflicts and find receipts

Branch `feature/iteration-6-2` continues from 6.1 with no new packages or
schema changes. CSV previews compare previously recorded references with
the ledger. Writers can restore references or explicitly exclude conflicting
rows before another preview. History now supports search, source filters,
oldest/newest ordering, exclusions and a view of changed or unavailable entries.
[Local update and verification](docs/TEST_DATA.md#iteration-62).

## Iteration 6.1 · Repeat imports and reconciliation history

Use [the Windows update guide](docs/ITERATION_6_1.md) for branch
`feature/iteration-6-1`. The schema stays at `d604f8ab72c1`.
Under **Reports & imports**, save account-specific column mappings, check
possible duplicates across sources and inspect confirmed imports. A
read-only Zoho Books India connection is optional and requires server setup.
[Try the fictional data](docs/TEST_DATA.md#iteration-61).

## Iteration 6 · Reports and statement reconciliation

The original branch is `feature/iteration-6`. Back up the local database and apply
[the Windows update](docs/ITERATION_6.md#local-update-on-windows) before importing.
The new revision is `d604f8ab72c1`. No new packages are required from 5.6.

- Open **Reports & imports** for cash by account, period and category.
  Check overdue invoices and bills, export CSVs or print the selected report.
- In a writable workspace, preview a signed or debit/credit statement.
  Map the columns, check possible matches and compare the projected closing
  balance before saving. [Test with fictional records](docs/TEST_DATA.md#iteration-6).
- Iteration 6.0 used file imports. Scheduled checks are available from 6.4.

## Iteration 5.6 · Workspace navigation and feedback

Start both servers. The demo and signed-in workspace share a cash overview.

- Search opens from the toolbar or **Ctrl+K**. Use the arrow keys, Enter
  and Escape. Selected filters, tabs and chart ranges share a moving
  indicator. Loading placeholders give way to the corresponding report.
- During analysis, the last preview stays visible for the same ledger
  revision. A moving bar means work is in progress. It does not measure
  the percentage complete. [Check the interactions](docs/TEST_DATA.md#iteration-56).
- Select a balance card to open its records. Choose a scheduled receipt
  or bill on the timeline to see its exact record.
- Use **Search workspace** or **Ctrl+K** (**Cmd+K** on Mac) to find a
  customer, bill, transaction, account or report. Use **Back** to return
  to a previous search or draft.
- **Insights → Payment risk** now opens a read-only preview. Compare the
  first shortfall, recovery date and spending limit under different delays.
  Choose an invoice to see its impact. Use **Run analysis** to start
  tracking predictions in a writable workspace.
- In **Budget planner**, test a one-time expense or monthly series with a
  cash reserve. Transfer it to **Budgets & bills** for review. Only saving
  the form creates bills. [Try the walkthrough](docs/TEST_DATA.md#iteration-55).
- Use the report tabs for individual customers, combined delays, cash
  simulations and prediction quality. Cash flow and Customers remain available.
- Open **Prediction quality** to see why a method was chosen, how often
  each risk group paid late and whether a simpler estimate did better.
  [Run the offline comparison](docs/ITERATION_5.md#offline-validation)
  with fictional payments or a local CSV.
- With two or more pending invoices, check the combined receipt scenarios.
  Compare the bills affected, early collection amounts and deadlines.
  [Test the ₹90,000 example](docs/TEST_DATA.md#iteration-52) or open
  [the assumptions](docs/ITERATION_5.md#overlapping-delays).
- Select an invoice to see which bills a delay could affect and how much
  to request by each deadline. Each estimate moves one receipt at a time.
- Choose **Review in Decision Lab** to compare options without changing
  your manual scenario. Use **Back** to return to your previous view.
- Explore scheduled and simulated cash for 7, 30 or 60 days. Select a date
  on the chart to compare its typical balance and range with the schedule.
- Check customer delay probabilities, estimated days late, data coverage
  and the separate historical test in **Prediction quality**.
- Writable workspaces save numeric model parameters and first predictions.
  Repeating a run reuses the same model until settled history changes.
  Viewers have read-only estimates. Demo history is fictional.
- See [training, monitoring and the optional daily worker](docs/ITERATION_5.md)
  and the [local walkthrough](docs/TEST_DATA.md#iteration-5).

## Iteration 4.5 · Planning and corrections

On `feature/iteration-4-5` stop the API, back up the local database and
verify the migration target is `arthora_dev` on `127.0.0.1`. Use the
[Windows migration steps](docs/PROJECT_STATE.md#iteration-3-checkpoint)
from the backend virtual environment. The 4.5 head was `b5a15e04d701`.
The migration adds schedule and activity tables, series identifiers and a
transaction reversal flag. Existing postings, users and amounts are preserved.

- **Decision Lab** lets you lock bill dates and compare combined actions
  against single changes. Review a plan and save an approval with a note.
  Approval records the decision. Actual collection and payment remain manual.
- **Transactions** includes **Activity history**, **Reverse instalment**
  and **Match record**. Select an existing expense to settle a planned bill,
  or an inflow to settle an expected customer payment. Review the amount left
  and choose **Confirm match**. Cash and spending are already recorded.
  A smaller entry partially settles the item. A larger one cannot be split
  across multiple bills. For an open **monthly** budget, a larger expense
  in the same category and calendar month, on or before the due date, can
  be matched in full. The preview shows the overrun. The plan stays unchanged
  and the balance due becomes zero. Exact historical matches are still supported.
  Search with fragments such as `off ren` for Office Rent, a date, an amount
  or a bill ID. Expand **Why other records can’t be matched** for details.
- **Budgets & bills** includes monthly schedule editing, optional automatic
  extension, report filters and separate filtered and full CSV downloads.
  Identical saved bills appear together. Use **Review by ID** to inspect each
  before changing it. Each active ID still contributes to financial totals.
- **Cash forecast** shows totals for the selected range. Open alerts above
  any workspace section for overdue items, overspending and cash shortages.
  Where supported you can enable browser notifications while the app is open.

Try the [Iteration 4.5 walkthrough](docs/TEST_DATA.md#iteration-45).
The public demo supports the read-only comparisons and reports.

## Business insights

Open **Insights** in the demo or your own workspace.

- **Cash flow** compares the last 7, 30 or 90 days with the preceding period.
  Choose a bar, spending category or unusual expense to inspect the transactions.
  Expand any month to see its expense categories.
- **Customers** shows unpaid amounts after partial receipts. Filter by due
  date or choose a customer to review their payment records.
- **Payment risk** estimates the chance of a cash shortage and shows how late
  payments could affect your business. Select **Run analysis** in a private
  workspace, or try a delay manually in **Decision Lab**. The demo uses
  fictional payment history.

## Current balance corrections

In **Cash accounts**, choose **Adjust balance** for an active account. Set
today's balance directly or enter how much to add or subtract. Check the
preview and save. The opening balance stays unchanged. To correct a mistake,
record another adjustment. You can review both under **Transactions → Filters
→ Balance adjustments**.

Use an ordinary transaction for real sales, expenses or fees. Adjustments only
correct recorded cash. They affect forecasts without increasing reported
income or spending. The branch `feature/current-balance-adjustments` uses the
custom-categories database revision without another migration.

## Custom categories

On `feature/custom-categories`, open **Category** in Transactions or Budgets
& bills and choose **Create custom category**. Saving selects the new name
without submitting the financial record. Expense and budget suggestions are
shared across the business. Income suggestions are separate.

This branch adds one table after Iteration 4. Stop the API, confirm your
migration settings target the local database, then run
`python -m alembic upgrade head` from `backend` before restarting the servers.
The revision on the custom-categories branch was `f63d128bd7a0`.

## Iteration 4 · Budget review and payment decisions

On `feature/iteration-4-budget-and-decisions`, open **Budgets & bills** for a
monthly budget comparison, category alerts and a CSV report. In **Decision Lab**,
choose one or more customer delays and a maximum bill extension, then compare
cash impact. Arthora ranks same-day bills by priority and previews individual
changes to payment timing. The previews do not write to your accounts.

Both features are available in the fictional demo and signed-in workspace.
The branch includes the earlier settlement, void, balance and navigation fixes.
It uses the Iteration 3 schema at `a31c9572b4de`. Restart both the API and
frontend after switching. See [test scenarios](docs/TEST_DATA.md#iteration-4)
for a reproducible comparison. The hosted preview remains separate.

## Local development

Create a Python 3.12 virtual environment and install `backend/requirements.txt`.
Copy `backend/.env.example` to `backend/.env` and set local database credentials.
Copy `backend/.env.migration.example` to `backend/.env.migration` and configure
a separate migration user using the `MIGRATION_DB_*` variables in the example.
From `backend`, run `alembic upgrade head` against
your local MySQL database. Then run `uvicorn app.main:app --reload`.

From `frontend`, run `npm ci` and `npm run dev`. The Vite server proxies API
requests to port 8000. Seed a fictional demo with `python seed_demo.py`
from `backend` after migrations. Use a disposable local database for testing.

Run `python train_delay_model.py` from `backend` to evaluate the synthetic
payment dataset. Artifacts are ignored by Git. Treat model files as trusted
local artifacts only.

## Production preview

The earlier v0.1 preview demonstrates cash forecasting and customer delay
scenarios with fictional records. Development features listed above require
the corresponding branch. Production deployment and live database changes
are a separate release step.
