# Arthora functional test data

## Start here

Use the [Iteration 7.2 setup](ITERATION_7_2.md) for the migration and first
sign-in with an older test account. The loader now reads a real verification
code from the local development mailbox. Run it on the same machine and
checkout as the API with `AUTH_MAIL_MODE=local` and `APP_ENV=development`.

Use the local FastAPI server connected to the local development database
(`arthora_dev` for the existing Windows setup). Do not run the loader against a
backend connected to the production database. From the repository root, with
the backend already running:

```powershell
python scripts/seed_test_workspace.py
```

The script uses the existing HTTP API and creates a new fictional workspace
on each run. It never deletes or edits your previous records. It prints
a generated email and password. Sign into that account through the local
frontend (usually http://localhost:5173).

The default dataset includes 2 accounts, 231 posted transactions, 77 customer
payment records (72 received, four pending, one cancelled) and eight budget
records (six planned, one paid, one cancelled). The script also verifies
the main API totals, forecast, both delay simulations, rejected CSV imports,
anomaly and ML risk status.
The dates are relative to the API's current date. The reference CSVs and
`verified_results.json` are written to a new folder under
`$HOME/Arthora-Test-Data`. They contain the actual IDs and dates assigned by
the API. The password is only printed in the terminal.

To see the result for a business with too little payment history, use:

```powershell
python scripts/seed_test_workspace.py --minimal
```

This creates a separate workspace with the same current balance, 15 recent
transactions and no historical invoices. Expected risk status is
`insufficient_data`. If your backend port is different, pass `--port 8001`
(or the actual local port). The script only calls the loopback address.

## Expected baseline

D means the date shown in the Overview when the dataset is created. Run the
checks before editing any records. Rolling 30-day figures change as days pass.

| Measure | Expected INR |
| --- | ---: |
| Current account balance | 48,000 |
| Cash counter balance | 22,000 |
| Total available cash | 70,000 |
| Last 30 days inflow | 1,30,000 |
| Last 30 days expenses | 1,15,000 |
| Last 30 days net flow | 15,000 |
| Pending customer payments | 2,80,000 |
| Planned bills | 2,80,000 |
| Projected closing balance | 70,000 |
| Baseline minimum balance | 20,000 |
| Baseline maximum funding gap | 0 |

### Spending donut

| Category | Last 30 days amount (INR) |
| --- | ---: |
| Inventory | 45,000 |
| Salaries | 25,000 |
| Rent | 20,000 |
| Transport | 17,000 |
| Utilities | 5,000 |
| Marketing | 3,000 |
| Total | 1,15,000 |

### Future schedule

| Date | Movement | Amount (INR) | Baseline balance (INR) |
| --- | --- | ---: | ---: |
| D+3 | Supplier payment | -50,000 | 20,000 |
| D+5 | Ganga Retail | +1,00,000 | 1,20,000 |
| D+8 | Staff wages | -80,000 | 40,000 |
| D+12 | Magadh Traders | +80,000 | 1,20,000 |
| D+15 | Utility bill | -30,000 | 90,000 |
| D+18 | Mithila Distributors | +60,000 | 1,50,000 |
| D+21 | Stock replenishment | -70,000 | 80,000 |
| D+30 | Advertising campaign | -30,000 | 50,000 |
| D+45 | Supplier instalment | -20,000 | 30,000 |
| D+50 | Koshi Retail | +40,000 | 70,000 |

Cancelled receipts and paid/cancelled budgets must not appear in the schedule.
The seeded utility bill is a single stored occurrence. Only new multi-month
schedules create additional bills.

### Decision Lab scenarios

| Inputs | Maximum funding gap (INR) | First shortage | Closing balance (INR) |
| --- | ---: | --- | ---: |
| No delay | 0 | None | 70,000 |
| Ganga Retail +15 days | 60,000 | D+8 | 70,000 |
| Ganga Retail and Magadh Traders both +15 days | 90,000 | D+8 | 70,000 |

In the double-delay case, 1,80,000 in receipts move later. Staff wages and the
utility bill become unfunded; the lowest balance is -90,000 on D+15.
The original forecast and customer payment records must remain unchanged
after running either simulation.

## Current feature acceptance checklist

| Feature | Test and expected result |
| --- | --- |
| Sign-in and sign-out | Sign in with generated credentials, sign out, and sign in again. An incorrect password fails. |
| Workspace isolation | Run the script twice. Each account sees only its own data; the public demo remains separate. |
| Account CRUD | Add a temporary cash account with 1,000 opening cash, edit name/balance, delete the unused account. Returning to the original two accounts restores the baseline. |
| Transaction CRUD | Add a temporary 1,000 inflow to Current account dated D or earlier. Cash increases to 71,000. Edit to 1,500, cash becomes 71,500. Delete it to restore 70,000. |
| Category suggestions | Switch the transaction type between inflow/outflow. Check suggestions and a custom category. |
| Validation | Negative/zero transaction amount, future transaction date, missing account, and transaction before account opening are rejected. |
| Customer payments | Add a temporary 10,000 pending receipt due D+7. Expected receipts become 2,90,000. Change amount/status and remove the test record. A received status requires a valid receipt date at or before D. |
| Budget CRUD | Add a temporary optional bill of 5,000 on D+10. Planned expenses become 2,85,000. Edit it and delete it to restore 2,80,000. |
| CSV import success | Import `transactions_valid_extra.csv` into Transactions. Exactly one row is added and cash becomes 71,000. Delete that row after testing. |
| CSV duplicate | Import `transactions_already_imported.csv`. It must reject the duplicate and leave cash unchanged. These records are already present. |
| CSV atomicity | Import `transactions_invalid_batch.csv`. The second row has a future date; neither row may be inserted. |
| Spending graph | Verify all category totals, INR formatting, legend selection, light/dark readability. |
| Forecast and simulation | Compare against the baseline and scenario tables. Check that graphs and timelines update after changes. |
| Analytics | Monthly spending is populated. The exceptional 10,000 transport transaction must appear among anomaly flags. |
| Payment-delay ML | In Insights → Payment risk select Run analysis. Full history should return estimated risk with probability in [0, 1]. Minimal history should return insufficient data. The API results file also contains the evaluation metrics and per-payment predictions. |
| UI | Switch dark/light themes, use all navigation links, check profile, return to home and demo, and resize to phone width. Check chart labels, clipping and scrolling. |

The reference CSVs for accounts, payments and budgets are for inspection/manual
entry. Only transactions have a CSV import endpoint in this iteration.

## Product acceptance tests

These checks include future work. Some cannot be run through the current UI until
the relevant feature is implemented. Keep this dataset for regression testing
and make a fresh QA workspace for each destructive or incompatible scenario.

| Planned feature | Acceptance test |
| --- | --- |
| Horizon-aware forecasts | For explicit scheduled occurrences only, D+7 balance 1,20,000, D+30 balance 50,000, D+60 balance 70,000. Recalculate when generated recurrence is enabled. |
| Budget variance | Plan transport at 10,000 for the same period as the 17,000 actual transport expense. Expected overspend 7,000 (70%). Use one calendar month for both amounts. |
| Multi-step mitigation | With the double delay, shortage reaches 90,000. Priority logic must attempt to protect wages and other critical obligations, explain the proposed changes and respect locked due dates. A separately modeled cash injection of 90,000 before D+8 would cover this schedule. Simulations must not silently change records. |
| Overdue and partial payments | Add a pending 12,000 receipt due D-5 and issue date D-20. Test overdue labeling, partial payment handling and risk estimates. |
| ML data pipeline | The 72 settled invoices have repeated customer IDs, differing delay rates and issued/due/actual dates. Verify time-separated features, training and holdout metrics, independent evaluation, persisted model versions, unseen-customer fallback and monitoring. Synthetic metrics are test evidence only. |
| Alerts | Double-delay scenario should identify the D+8 shortage and affected commitments. Alert delivery and deduplication are pending. |
| Reports | Export current figures and compare the report against the verified baseline. Apply filters and check that cancelled items and duplicates are handled. |
| Accounting integration | Use fictional CSV/reference records for mapping, ID-based deduplication, failed imports and reconciliation. Connector-specific testing needs a sandbox connection once implemented. |
| Account verification and security | Test email confirmation before access, expired or reused codes, password reset, rate limits, remote sign-out and optional 2FA. See [the security checklist](ITERATION_7.md#test-with-a-disposable-account). Use a controlled test mailbox for actual email delivery. |

The dataset deliberately contains a cancelled order, paid and cancelled bills,
a recurring flag, a new customer without history, variable historical delays,
and a spending outlier. No bank connection, genuine personal data or real
business payment is used.

## Iteration 2 · Record lists and interactive charts

Use the full seeded workspace before editing the test records. The following
checks use the date on which the dataset was created.

| Screen | Action | Expected result |
| --- | --- | --- |
| Transactions | Open the list and move to page 2 | 231 records, 15 per page. Page 2 starts at 16. |
| Transactions | Choose Oldest first | The earliest transaction appears first, on page 1. Recently added uses insertion order even for backdated entries. |
| Transactions | Filter to Transport and choose Highest amount | Six matches. The ₹10,000 exceptional freight expense is first. Searching for freight leaves one. |
| Transactions | Set both dates to D−6 | The range includes both boundaries. Reversing the dates shows a validation message. |
| Customer payments | Choose Pending and Oldest first | Four matches. Ganga Retail is due first. |
| Budgets & bills | Choose Critical | Only Supplier payment and Staff wages remain. |
| Cash accounts | Filter by Cash | Only Cash counter remains. Account dates refer to opening dates. |
| Overview | Select Inventory in the donut or legend, then View transactions | One ₹45,000 outflow from the last 30 days. Reset restores the full list. |
| Cash forecast | Select 7D, 30D, 60D and All | Closing cash is ₹1,20,000, ₹50,000, ₹70,000 and ₹70,000 respectively. |
| Decision Lab | Compare the two 15-day delays above, then inspect D+15 | Delayed closing cash is −₹90,000. The original plan shows ₹90,000. |

The range buttons change the chart only. They include the end date and carry
the last daily balance forward on dates without entries. Summary cards and
the full timeline retain the entire schedule. The graph shows each day's
closing cash. Use the timeline to check individual movements on the same day.

In the frontend directory, run `node --test tests/records-and-charts.test.mjs`
with Node 24 for the query and forecast window tests.

## Iteration 3 · Payments and monthly schedules

Start with a fresh full QA workspace after migrating the local database.
The checks below are sequential. Use the Current account for every payment.

| Step | Action | Expected result |
| --- | --- | --- |
| 1 | In Budgets & bills choose Pay on Supplier payment, then Partial payment and ₹10,000 today | ₹60,000 cash, ₹40,000 left on the bill, ₹2,70,000 planned, ₹55,000 Inventory spending. Closing cash remains ₹70,000. |
| 2 | Pay the remaining ₹40,000 | Cash is ₹20,000. The supplier bill leaves the schedule. Inventory now totals ₹95,000. The two linked outflows are locked. |
| 3 | Create a new ₹500 Utilities bill with Paid status today | Cash is ₹19,500. Utilities totals ₹5,500 in the last 30 days. |
| 4 | Receive ₹40,000 against Ganga Retail QA-PENDING-01 | Cash is ₹59,500. The invoice has ₹60,000 left. Expected receipts are ₹2,40,000. Simulations use the outstanding amount. |
| 5 | Receive the remaining ₹60,000 | Cash is ₹1,19,500. The invoice leaves the schedule. Closing cash remains ₹69,500. |
| 6 | Add a ₹2,000 planned monthly rent bill for three months starting 31 January 2028 | Three independent bills due on 31 January, 29 February and 31 March. Planned spending increases ₹6,000. |
| 7 | Open transaction filters and use Tab to reach search, sort and date inputs | Each field has a single keyboard focus outline. Date fields stack on narrow screens. |

Paid bills dated outside the last 30 days affect the account and ledger but
are outside the Overview donut window. Historical payments in the QA dataset
already have matching ledger entries. Do not manually add another transaction
for a payment recorded through Pay or Receive.

### Correct a bill entered by mistake

On a fresh QA workspace, create a paid ₹500 Utilities bill dated today.
Overview should show ₹69,500 cash and ₹5,500 Utilities. Choose **Void bill**
in Budgets & bills. Dismissing the confirmation leaves the payment intact.
Confirming restores ₹70,000 cash and ₹5,000 Utilities, including after reload.
The bill remains visible as Voided. Its original transactions stay in the
database and are excluded from active spending, cash and analytics.

Voiding cancels the entire bill, including all linked instalments and any
unpaid remainder. Use it only for data entry mistakes. It cannot issue a bank
refund or undo a real payment. For historical bills without links, deleting
the bill alone leaves manually entered expenses unchanged. Inspect the exact
transaction before correcting it. Similar names or amounts cannot prove a match.

### Check account balances and forecast updates

Use a fresh QA workspace. Keep Cash forecast open in a second tab in the same
browser and workspace. Check the figures below without refreshing either tab.

| Action | Current account | Cash counter | Cash today | Forecast closing |
|---|---:|---:|---:|---:|
| Start | ₹48,000 | ₹22,000 | ₹70,000 | ₹70,000 |
| Spend ₹1,500 from Cash counter on Utilities today | ₹48,000 | ₹20,500 | ₹68,500 | ₹68,500 |
| Edit that expense to ₹500 and move it to Current account | ₹47,500 | ₹22,000 | ₹69,500 | ₹69,500 |
| Delete that expense | ₹48,000 | ₹22,000 | ₹70,000 | ₹70,000 |
| Increase planned Staff wages from ₹80,000 to ₹85,000 | ₹48,000 | ₹22,000 | ₹70,000 | ₹65,000 |

The Cash counter opening balance stays at ₹5,000 throughout. After the first
expense, the Overview chart should show ₹6,500 for Utilities. After deletion
it should show ₹5,000 again. Move the Staff wages due date to another future
day and check that the forecast timeline moves the outflow to that day.

### Switch sections without losing work

Run these checks in one browser tab with a fresh QA workspace.

1. In Decision Lab, choose **+15 days** for Ganga Retail. Compare cash impact,
   choose **30D** and scroll to the result. Open Cash forecast and select **60D**.
   Return to Decision Lab. Expect the same delay, result, chart range and scroll
   position without another simulation request. Cash forecast should retain **60D**.
2. In Transactions, expand Filters, sort by Oldest first and open page 2.
   Start a new transaction, enter an amount and leave it unsaved. Visit Profile
   and return. The draft, expanded filters, sort order and page should remain.
   Repeat with drafts in Cash accounts, Customer payments and Budgets & bills.
3. In Overview, select Utilities and choose **View transactions**. Expect a
   fresh Utilities filter for the chart period and the same unfinished form.
   Navigate normally and return. The filter should stay in place.
4. Run the analysis under Insights → Payment risk. Switch sections and return.
   The result should still be visible without another analysis request.
5. Increase planned Staff wages to ₹85,000 and save. Return to Decision Lab.
   Expect an updated comparison with the same 15-day delay and chart range.
   Record the full Ganga Retail receipt. Returning to Decision Lab should now
   explain that the selected payment is no longer pending.
6. Repeat the navigation checks with the mobile menu. Sign out and back in.
   The earlier draft and filters should be gone. Demo sections should also
   retain their own independent searches and chart ranges while navigating.

Section state lives in memory. Reloading the page, leaving the workspace for
home, changing business or signing out clears unsaved work. Use **Save** to
keep a record beyond the current visit.

## Iteration 4

Use a fresh QA workspace. D is the day the workspace was seeded.

1. Under **Budgets & bills**, choose a month and expand **Category breakdown**.
   Create a ₹10,000 planned bill for a unique category due today. Record a
   ₹17,000 outflow in the same category today. The category shows ₹7,000
   over budget (70%) and ₹10,000 unpaid. A manual transaction does not settle
   a bill. Delete the manual outflow before testing **Pay**. Pay ₹4,000
   toward this bill and check ₹4,000 spent, ₹6,000 unpaid and ₹6,000 below
   budget. Void the bill. Both linked entries should disappear from the report.
2. Download the CSV. Compare the totals with the monthly cards. The export
   includes every category on the Iteration 4 branch. In 4.5 choose Export full month. Select
   another month, leave the section and return. The month should persist.
3. In a fresh workspace delay Ganga Retail by 15 days. Staff wages first
   fall short on D+8. Peak shortage is ₹60,000. Collecting ₹60,000 by D+8
   would cover the shortfall, leaving ₹40,000 on D+20.
4. Also delay Magadh Traders by 15 days. Expect a ₹90,000 peak shortage.
   The staged request for Ganga Retail is ₹60,000 on D+8 and ₹30,000 on
   D+15, with ₹10,000 still arriving on D+20. Projected closing cash stays
   ₹70,000. The actual ledger, open invoices and due dates must be unchanged.
5. For a separate test, use ₹50,000 opening cash, a ₹30,000 receipt on D+1
   and three bills on D+3. Use ₹50,000 critical wages, ₹5,000 normal stock
   and ₹10,000 optional ads. Delay the receipt by six days. With seven days
   allowed, the ₹15,000 peak drops to ₹5,000 by moving ads or ₹10,000 by
   moving stock. Each option stands alone. With **Keep all dates fixed**
   only the early receipt option should remain.

Run `node --test tests/*.mjs` from the frontend with Node 24. Run
`python -m pytest -q` from the backend with the virtual environment active.

## Custom categories

1. Start a Money spent transaction. Enter an amount and choose **Category**
   → **Create custom category**. Enter “Office Supplies” and save the category.
   The draft amount should remain and the category should be selected.
2. Cancel the transaction. Refresh and open a new bill. Search for “offi”
   and select Office Supplies with the keyboard or touch.
3. Create “ office   SUPPLIES ” again. Expect the existing name to be selected
   once. Blank names should fail. Cancel the bill and check that no amounts
   changed. Creating a category alone never posts money.
4. Check that the expense label is absent from Money received and from a
   different workspace. An imported expense category should also be available
   for a new bill.

## Current balance adjustments

Use a fresh QA workspace. In Cash accounts, adjust the Cash counter account.

| Action | Current balance | Workspace cash | Opening balance |
|---|---:|---:|---:|
| Initial | ₹22,000 | ₹70,000 | ₹5,000 |
| Set balance to ₹20,250 | ₹20,250 | ₹68,250 | ₹5,000 |
| Add ₹750.50 | ₹21,000.50 | ₹69,000.50 | ₹5,000 |
| Subtract ₹500.50 | ₹20,500 | ₹68,500 | ₹5,000 |
| Preview zero and cancel | ₹20,500 | ₹68,500 | ₹5,000 |

Check the following after saving.

- The other account stays at ₹48,000. Cash forecast starts at the updated
  workspace cash. Spending categories, budget variance and income stay unchanged.
- In Transactions, filter by Balance adjustments. The three entries include
  signed differences and any reasons supplied. They have no edit or delete action.
- Keep the adjustment form open in one tab and post a change for the same account
  in another. The original form must require a fresh review of the balance.
- Record a regular expense. It reduces the new balance and appears in spending.

## Insights walkthrough with a fresh QA workspace

1. Under **Cash flow**, check the 30-day totals of ₹1,30,000 received,
   ₹1,15,000 spent and ₹15,000 net. Review the ₹10,000 Transport expense
   against the ₹1,450 median. Check that the link filters by day and category.
2. Try 7 and 90 days. Select a pair of bars and open the expenses for just
   those dates. Expand a month to inspect a category across that month.
3. Under **Customers**, check ₹2,80,000 outstanding and ₹1,00,000 due soon.
   Open Ganga Retail and verify the pending customer filter. Return to
   Transactions and verify the previous transaction filters are unchanged.
4. Under **Payment risk**, run analysis and review the simulated shortage
   and customer estimates. In a minimal workspace check the history message.
5. Partially receive an invoice and check that the unpaid amount falls by
   the receipt amount. Check that it only joins payment history after full
   settlement. Void a paid bill and confirm its spending disappears.

## Iteration 4.5

Use fictional data in a disposable local workspace. Verify Alembic reports
`b5a15e04d701` before starting. Use a new workspace for step 1.

1. Start with ₹50,000 cash. Enter ₹50,000 critical wages, ₹10,000 optional
   ads and ₹5,000 normal stock all due in three days. Schedule a ₹30,000
   receipt in five days. Delay it two days and allow seven days of extension.
   Decision Lab should show a ₹15,000 peak gap and a combined plan with zero
   gap. Fix the ads date and compare again. ₹10,000 should remain uncovered.
   Approve the plan with a note. Verify history and unchanged balances and dates.
2. Create three monthly ₹1,000 bills starting on a 31st. Part-pay the first
   by ₹400. Apply ₹1,200 to all unpaid occurrences and append one month.
   The first still has ₹600 outstanding. Verify the shorter calendar months.
   Enable rolling. Reload twice and verify that no duplicate months appear.
3. Reverse the ₹400 instalment in Transactions with a reason. Verify the
   restored bank balance, ₹1,000 due, spending chart, forecast and activity.
   Record the correct payment. Test the same flow for a customer receipt.
4. In the seeded QA workspace select an unlinked transaction matching a
   historical paid bill, or create a matching manual expense first. Select
   Match record and confirm the source. Cash should stay unchanged.
5. Filter the budget report by category, overspending or unpaid balances.
   Compare cards with the filtered CSV, then export the full month. Change
   the forecast range and check receipts, payments, closing cash and peak gap.
6. Add an unbudgeted expense. Mark its alert read, reload and change the
   amount. The new amount should appear unread. Delete the expense and
   check the alert clears. Browser notifications are optional.

## Transaction matching regression

1. In a fresh workspace create a ₹50,000 bank account, a planned ₹10,000
   Rent bill due today and a separate ₹4,000 Rent expense dated today.
   The bank is now ₹46,000. Leave the bill unpaid.
2. Under Transactions choose **Match record** for the expense, select the
   bill, verify ₹6,000 will remain due and click **Confirm match** without
   a note. Check for one transaction, ₹46,000 in the account, ₹4,000 spent
   and ₹6,000 unpaid in the budget and forecast.
3. Match a separate ₹6,000 expense to the same bill. Verify Paid, ₹40,000
   in the account, ₹10,000 spent, zero due and two transactions. The original
   expenses should now show the linked bill ID. Review Activity history.
4. Try a ₹10,000 pending invoice with separate ₹3,000 and ₹7,000 inflows.
   Verify full receipt uses the final transaction date. Earlier entries than
   the issue date or previous instalment must be excluded.
5. Check that an expense larger than a one-time bill’s balance cannot be matched.
   In another tab, settle the selected bill before confirming. A stale
   confirmation must fail without changing either record.

### Monthly budget overrun

1. Add a ₹3,000 monthly Parking budget due on the last day of this month
   and a ₹5,000 Parking expense today. Check the bank balance.
2. Choose **Match record**, search for `park` and select this month's budget.
   Check the preview shows ₹2,000 over budget and ₹0 due. Confirm once.
3. Verify the balance did not change again. Check the budget still shows
   ₹3,000 planned, ₹5,000 paid, and no further forecast outflow for this
   occurrence. Next month should still show ₹3,000 due.
4. Reverse the expense in the test workspace. Verify the full ₹5,000 is
   restored, the budget reopens and ₹3,000 is due again.

### Bill search and duplicate checks

1. In a test workspace, record a ₹3,000 expense. Open **Match record** and
   search for `off ren`. Leave the matcher open.
2. In **Budgets & bills**, create a planned Office Rent bill for ₹10,000.
   Return to Transactions. Confirm the search remains and the new bill appears.
3. Try to save the same bill again with extra spaces and different letter case.
   Expect a duplicate warning and no increase in forecast obligations.
   A bill due next month should appear separately.
4. Match the expense to the first bill. Check ₹7,000 remains due and the
   balance stays unchanged. An ₹8,000 expense should show why it cannot match.
5. If older identical bills exist, verify one row with an ID selector. Check
   the selected ID before editing. Each saved ID retains its own history.

## Iteration 5

1. On the migrated local database use the full fictional QA workspace. For
   a new one, run `python scripts/seed_test_workspace.py` from the repository
   root while the API runs on port 8000. Keep the generated login private.
2. Under **Insights → Payment risk**, run the analysis. The original fixture
   has 72 dated receipts and four pending payments. A minimal fixture should
   instead explain that more dated receipts are needed.
3. Open **Cash scenarios**. Change the horizon from 7 to 30 to 60 days. Inspect a date and compare
   scheduled cash with the median and shaded interval. With all dates,
   eventual collection removes uncertainty about the final balance.
4. Open **Prediction quality** and expand the test details. Repeat the run.
   Check that the model ID and tracked count stay the same. Switch tabs
   and return. The horizon should remain selected.
5. Add a planned bill due today. Verify the simulated cash changes, the
   saved model ID stays the same and the current bank balance is unchanged.
6. Receive one dated invoice in full. The history change should create a
   new version. Monitoring counts a result only when the receipt date is
   later than the first prediction date. Same-day results are excluded.
   Reversing the receipt returns it to pending and removes the outcome
   from evaluation. The original model can be reused.
7. Compare a second workspace with little history and the fictional demo.
   Neither should use the first workspace's private results.

### Customer payment impact

Run this on a fresh full QA workspace before changing the fixture.

1. Search customer payments for **Koshi**. Open **Decision Lab** and enter
   a manual delay of 17 days. Go to **Insights → Payment risk → Run analysis**.
2. Select the 60-day chart in **Cash scenarios**, then **By customer → Ganga Retail**. The ₹1,00,000 receipt is
   due on day 5. A delay past day 8 leaves ₹60,000 of staff wages uncovered.
   Check that the suggestion asks for ₹60,000 by day 8 and allows ₹40,000
   later. Compare **Magadh Traders**, whose delay adds no peak gap.
3. Select Ganga again. Choose **Review in Decision Lab** and verify the
   additional gap matches. Press **Back** and check the selection and 60-day
   range. Choose **Mithila Distributors → View invoices** and confirm one
   pending match. **Back** should restore Mithila.
4. Continue back through Insights to the manual scenario and the original
   payment list. Check that 17 days and the Koshi search remain. Verify the
   actual balance and payment dates have stayed the same.

## Iteration 5.2

Use a freshly seeded workspace and keep the dates unchanged. Run
`python scripts/seed_test_workspace.py` from the repository root, with
the local API running. The script checks these expectations automatically.
Each invocation makes a new test account. Keep its credentials private.

1. Open **Insights → Payment risk → Combined delays**. **Key pair** should
   show Ganga Retail and Magadh Traders. Both receipts move 15 days.
   Staff wages lose ₹60,000 of coverage on day 8. Utilities lose another
   ₹30,000 on day 15. The peak cash gap is ₹90,000.
2. The recommended plan requests ₹60,000 and then ₹30,000 from Ganga.
   Expand **Alternative**. The second instalment comes from Magadh.
   Both restore a zero gap, with ₹70,000 closing cash after all dates.
3. Open **Estimated delays** and compare the automatically selected dates.
   Expand the overlap comparison. Its percentages describe simulations,
   not the chance of the selected pair being late together.
4. Select **All +90 days**. Check ₹2,10,000 peak shortage. Choose
   **Compare in Decision Lab**. Verify the same shortage, then press
   **Back**. The selected scenario and prior manual inputs should remain.
5. Run `python scripts/seed_test_workspace.py --minimal` for a second
   workspace. Check fixed stress cases and the same ₹90,000 example
   without model probabilities. Neither preview should post transactions.

## Iteration 5.4

1. In the full QA workspace open **Insights → Payment risk → Run analysis**
   and select **Prediction quality**. Check that the saved version is
   `delay-v3`. Record the model ID and tracked count.
2. Expand **How were the estimates tested?**. Check the earlier dates and
   separate final test. If customer history was chosen, the selected and
   customer probability scores should match.
3. Expand **How often did customers actually pay late?**. The counts
   across all groups should add up to the settled final test count.
4. Run analysis again without editing any payments. Verify that the ID,
   tracked count and scores stay the same. A previously saved first
   prediction should survive the upgrade.
5. For an independent check, run the [offline benchmark](ITERATION_5.md#offline-validation).
   Compare its results with the benchmark table. A single QA workspace
   has different history and should not be expected to match that table.

## Iteration 5.5

Use a fresh full QA workspace. Complete the earlier checks before saving bills.

1. Open **Insights**. Compare **On schedule** with **If customers pay late**.
   In the original fixture, the spending limit today falls from ₹20,000
   to ₹0. Staff wages face a ₹60,000 gap on day 8. Select Ganga Retail
   to inspect what to request and by when. Use **Back** to return.
2. Select **Plan a budget**. Try ₹65,000 due today with ₹5,000 set aside.
   Use the suggested later date. The payment should fit from that date
   and the earlier shortfall should still be visible.
3. Switch to **On schedule**, set today as the first date and test three
   monthly payments of ₹40,000. Reduce to the suggested amount. Check
   **Customers**, then return to **Budget planner**. The inputs should remain.
4. Continue to the form. Verify amount, date, reserve, scenario and months.
   Confirm no bill was added. Cancel or complete the name and category,
   then save once. Three planned bills should appear. The account balance
   stays unchanged and the forecast refreshes.
5. Edit one unpaid bill. Changing its amount should replace that bill in the
   preview while keeping the other months. Cancel to leave the schedule intact.
6. With insufficient history, verify the fixed-delay options still work.
   In the public demo, verify the planner works without a save action.

## Iteration 5.6

1. Move a mouse across **Open business workspace** and the landing feature
   cards. The action should remain clickable at the edges. On a touch
   screen the controls should stay still. Try both themes.
2. Open **Explore demo** on a slow connection. Check that placeholders
   resolve to cash cards and charts. Refresh without leaving the page.
3. Click **Search workspace** and try **Ctrl+K**. Check typing, arrow keys,
   Enter to navigate and Escape to dismiss. Look up a customer in a signed-in
   workspace. After leaving search, the next search should be empty.
4. Change chart ranges, ledger filters and Insights tabs in quick succession.
   Verify the highlight follows the selected label after rotating a phone.
5. Open a transaction category near the bottom of the window and again
   near the top. Check that suggestions open where there is room, and that
   arrow keys, Enter, Escape and custom category creation still work.
6. Run analysis with a slow connection. The same-revision preview should
   stay visible. The button should disable while pending and recover after
   success or failure. Check the same feedback on sign-in and saving.
7. Enable reduced motion and repeat. Search, selection and progress should
   remain legible with no moving highlights, tilted cards or shimmer.

## Iteration 6

Use a fresh fictional workspace from [Start here](#start-here). Confirming
a statement posts ledger entries. Use the sample only for testing.

1. Open **Reports & imports → Cash report** for all accounts through today.
   The seeded closing cash is ₹70,000. Change the account and dates. Compare
   Summary CSV, Ledger CSV and print preview with the selected report.
2. Open **Outstanding**. Check both **To collect** and **To pay**. Open a
   row and go back. Partially settle one invoice in a separate test workspace
   and verify only the remaining amount appears.
3. Choose **Import statement**, select the current account, download the
   signed example CSV and preview it. The sample has ₹12,500 in and ₹2,500
   out. Verify a ₹10,000 increase for this account. Preview alone leaves
   the ledger unchanged. Enter a different closing balance and confirm
   the button is disabled. Clear it or enter the projected account balance.
4. Confirm once. Check two new transactions, the activity entry and
   ₹80,000 closing cash across all accounts. Preview the same file again.
   Both references should be skipped. Change the amount on one of those
   references and expect an error with no new posting.
5. Download the debit/credit example and keep the same references.
   Rename Reference to My ID and map it manually. Preview again.
   Both transactions should still be recognised across formats.
6. Record a ₹725 outflow today in the same account. Preview a new CSV
   containing only that debit with a fresh reference. Select the matching
   transaction, confirm and check that cash stays at ₹79,275. Importing the
   same file again should skip it.
7. A future date, repeated reference, or nonzero debit and credit on one
   line must prevent the whole file from posting. Check the public demo
   shows both reports and hides the statement import tab.

## Iteration 6.1

Use a fresh fictional workspace from [Start here](#start-here). No Zoho account is needed.

1. In **Reports & imports → Import statement**, select the current account.
   Use 01-monthly.csv or download the example and rename Reference to Bank code.
   On the first preview verify that Bank code is selected as Unique reference,
   the two sample rows are visible and the review shows ₹12,500 and −₹2,500.
   Columns already assigned elsewhere should be disabled. Save the mapping as
   Monthly bank. Cash must still be ₹70,000 across the workspace.
2. Switch accounts and check that Monthly bank disappears. Switch back, select
   it and load the same CSV. The two rows add ₹10,000 to the selected account.
   Enter a wrong balance and check that confirmation is disabled. Enter the
   projected **account** balance and confirm. All accounts now total ₹80,000.
3. Open **Import history**. Expand the latest receipt, check the balance match,
   two additions and ₹10,000 change. Open one entry and return to the batch.
   A later change to its amount should leave the original snapshot visible.
4. Before editing the ledger, preview the same file again. Both references
   should be recognised. Change only one reference. Resolve the possible
   duplicate with **skip this time**. No further posting is needed.
5. Rename Bank code again and check that the other columns stay mapped.
   Remove the saved mapping. Earlier receipts and cash stay intact.
6. With no provider configured, choose Zoho Books India and check for setup
   guidance. Switch back to CSV. Viewers have read-only history and the
   public demo shows neither statement import nor private history.

### Correcting values in a CSV preview

In a fresh test workspace preview 01-monthly.csv on Current account.
Choose **Date → Custom date**. Apply a valid earlier date to both rows.
Reset the second row and verify its original date. Change the second
category to Local delivery and the first amount to 13000. Check the original
file sample still shows 12500. After **Preview again** the change is
₹10,500 and projected account cash is ₹58,500. A repeated bank reference
or future date must block confirmation. Restore valid values and check
that the dashboard stays at ₹70,000 until confirming. Use a separate
workspace if running the original 6.1 checklist with unedited amounts.

### Recheck custom dates when the amount format changes

1. Select **Debit and credit columns** before loading `01-monthly.csv`.
   Preview the file. Arthora should detect **Signed (+ in / − out)** and
   map **Amount** without asking for separate debit and credit values.
2. Choose **Date → Custom date**. Apply 25 Dec 2026 to both rows, then
   change only the second row to 27 Dec 2026. Choose **Done**.
3. **Preview again** should remain clickable. Check the reviewed rows for
   ₹12,500 in on 25 Dec and ₹2,500 out on 27 Dec. In a fresh test account
   the projected change is +₹10,000. Stop before confirming.
4. Switch to the wrong amount format manually and preview. Check that
   the missing columns are explained and confirmation is unavailable.
   Switch back to **Signed** and preview again. Both dates should remain.

## Iteration 6.2

Stop the local servers and save any local changes. From the existing repo,
run these PowerShell commands for the first checkout.

```powershell
Set-Location "$HOME\Projects\working-capital-engine"
git status --short
git fetch origin
git switch --track origin/feature/iteration-6-2
```

If the branch already exists, switch to it and run `git pull --ff-only`.
Use the same local database and server commands as [6.1](ITERATION_6_1.md#local-update-on-windows).
There are no new migrations or dependencies. Use a fictional workspace only.

### Test conflict recovery

Use the 6.1 test workspace after importing the original `01-monthly.csv`
once, before editing its transactions or adding the parking expense.
Current account should have ₹58,000 and total cash should be ₹80,000.

1. Preview the original file again. Change both bank references to fresh
   values in the editor and preview. Open a linked transaction, then go
   back. Restore both original references and preview again. Both rows
   should be recognised. Nothing is posted.
2. Choose Current account and preview [09-mixed-conflicts.csv](test-data/09-mixed-conflicts.csv).
   The receipt of ₹12,500 is known. Row 3 shows ₹2,700 out versus ₹2,500
   in the ledger. Check that confirmation is unavailable.
3. Choose **Exclude row 3**, then **Preview again**. The only new movement
   is ₹425. Check the projected balance of ₹58,425. Undoing the exclusion
   must hide confirmation. Editing fields clears exclusions. Only CSV
   reference conflicts can be excluded. Invalid amounts, dates, missing
   fields and repeated references in a file still block the batch.
4. **Stop here to keep the original 6.1 balances for Tests 8–11.** In a
   separate fictional run, confirm the exclusion after previewing again.
   Expect one addition, two skipped including one exclusion, ₹58,425 in
   Current account and ₹80,425 overall. Replaying the file still flags
   row 3 and recognises the ₹425. No permanent ignore rule is created.

### Test history

Check **Import history**. Search for part of the account name, the person
who imported it, or an exact batch number such as `#123`. Filter by source
and try both sort orders. Open the mixed batch and verify its excluded row
and reason. Edit or delete a fictional imported transaction and revisit its
receipt. Toggle **Show changed or unavailable only** and **Show all entries**.
The original snapshot and closing balance should stay intact. Historical
receipts without snapshots can only show the information originally stored.
