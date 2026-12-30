# Iteration 6.1 · Repeat imports and reconciliation history

## Local update on Windows

Stop both local servers. Check the existing repository before switching.

```powershell
Set-Location "$HOME\Projects\working-capital-engine"
git status --short
```

Save any local edits first. For the first checkout run

```powershell
git fetch origin
git switch --track origin/feature/iteration-6-1
Set-Location backend
.\.venv\Scripts\python.exe -m alembic current
```

If the local branch already exists, use `git switch feature/iteration-6-1` and
`git pull --ff-only` instead of creating it again. Use the PowerShell session
configured for the local database. If you opened a new session, set the local
connection variables from the [Iteration 6 guide](ITERATION_6.md#local-update-on-windows).

- **d604f8ab72c1 (head)** means you can start both servers. No new migration
  or package installation is required after 6.0.
- **c518af09e326** means the previous migration is pending. Stay on the 6.1
  branch. Follow the [backup and local migration steps](ITERATION_6.md#local-update-on-windows)
  starting at “Back up the local database”. Verify both targets are
  `127.0.0.1:3306/arthora_dev` before upgrading.
- For an unexpected revision or connection error, check the local database
  and configuration before changing the schema.

Start the API from the backend folder

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In a second PowerShell terminal start Vite

```powershell
Set-Location "$HOME\Projects\working-capital-engine\frontend"
npm run dev
```

## Reuse a CSV format

Open **Reports & imports → Import statement** in a writable workspace.
Choose one active INR account. Preview the file and check the mapping.
The preview shows up to three source rows and highlights missing fields.
Use a UTF-8 file with comma, semicolon or tab separators. The test kit's
**Bank code** column is recognised as a fallback unique reference. In a real
statement use a stable per-transaction identifier such as a UTR. To reassign
a column, clear the existing selection before choosing it in another field.
After a change, choose **Preview again** before saving or confirming.
Give it a name and select **Save mapping**. This saves the headings and
amount format without posting any transactions. Choose the saved mapping
on the same account for the next file. Renamed columns need another preview.

Each account supports 20 named mappings. Removing one takes it out of the
workspace selector. The activity log retains its creation and removal.
Use plain column labels and descriptive names without confidential details.
The server processes the CSV for each preview and confirmation without storing the file.

## Correct CSV values before posting

1. Preview a CSV. Each selector lists file headings and a **Custom** option.
   You can also choose **Edit values** below the field. The file preview
   always shows the original data.
2. Use the date picker, type a category or choose a workspace suggestion.
   Dates, categories and descriptions can be applied to the whole file,
   including rows on later pages. Review the affected rows before posting.
   The account opening date and today bound the allowed dates.
3. Correct bank references and signed amounts, debits or credits per row.
   A bank reference identifies a transaction. Use **Destination account**
   to select or manage the actual bank account.
4. **Reset** restores one value. **Restore column** clears all edits to the
   field. Selecting another heading replaces that field's manual changes.
   Changing the file, account, format or saved mapping starts a new draft.
5. Choose **Preview again** to recheck each correction. Review the edited
   fields, potential matches and projected balance. Confirm once. Linking
   preserves the existing transaction. Corrections apply to new entries
   only and do not change the saved mapping or the source file.

A replaced reference can block a later import of the original file to
prevent double posting. Check Import history if this happens. The Zoho
connection stays read-only and uses the provider's original data.

## Review an import

**Reports & imports → Import history** shows confirmed batches, ten per page.
Expand a batch to open an individual movement. New receipts store the amount,
account and date at confirmation and flag later changes to those fields.
Deleted or reversed entries appear as unavailable. The balance is the account
balance immediately after posting. Earlier batches show the recorded counts
and any still-active entries, with no invented historical balance.
Workspace viewers can read history. The public demo has no private history.

If the same payment arrives with a different reference, same-date movements
with the same signed amount on this account appear for review. Link an
unlinked transaction, choose **skip this time** for a known duplicate already
linked under another reference, or add a genuinely separate movement.
A manual skip does not save the new reference and can appear next time.
Check the optional current balance before confirming. Both the browser and
server reject a mismatch. [Test the workflow](TEST_DATA.md#iteration-61).

## Zoho Books India

The optional connection is disabled by default. CSV and history work without
a provider. The server operator can connect **one** workspace and account
per deployment. Only that workspace's owner can request a Zoho preview or
confirmation. Configure these variables privately in the backend environment
and restart the API.

| Setting | Value |
|---|---|
| `ZOHO_WORKSPACE_ID` | Arthora workspace ID, the number after /workspaces/ in an API request |
| `ZOHO_ACCOUNT_ID` | Arthora destination account ID from the account selector |
| `ZOHO_ORGANIZATION_ID` | Zoho Books India organisation ID |
| `ZOHO_BANK_ID` | Matching Zoho bank or cash account ID |
| `ZOHO_ACCESS_TOKEN` | Short-lived access token with ZohoBooks.banking.READ |

Use a controlled test organisation first. Follow Zoho's
[OAuth guide](https://www.zoho.com/books/api/v3/oauth/) for the India data
centre and verify the [API domain](https://www.zoho.com/books/api/v3/introduction/).
Keep tokens out of chat, Git, screenshots and frontend settings. When the token
expires, replace it on the server and restart the API. Unset the token and
restart to disable the connector. No automatic refresh or scheduled sync is enabled.

Select **Zoho Books India** under **Import source** and choose up to 31
inclusive days. The connector reads [bank transactions](https://www.zoho.com/books/api/v3/bank-transactions/)
through the India API. Preview and confirmation each fetch the range again.
A changed preview, rate limit, failure on any page or invalid record stops the
import. After a rate limit wait before retrying. Entries are never written
back to Zoho. A previously confirmed batch stays in Arthora if Zoho later changes.

The first version accepts INR bank and cash accounts and up to 1,000 source
records. It ignores excluded entries. It checks the direction of deposits,
sales without invoices, expense refunds, contributions, interest, other
income, drawings and expenses against the asset ledger. Unsupported types,
transfers and uncategorised rows require a narrower range or a reviewed CSV.
Test coverage uses mocked provider responses. Before enabling real accounts,
verify directions, dates, duplicate detection and closing cash against the
same statement in a Zoho test organisation.
