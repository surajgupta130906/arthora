# Iteration 6.3 · Zoho Books India connections

Use this guide from the 6.2 branch. Stop both local servers and check your
working tree. Keep any local edits safe before switching.

```powershell
Set-Location "$HOME\Projects\working-capital-engine"
git status --short
git fetch origin
git switch --track origin/feature/iteration-6-3
```

If already checked out locally, use `git switch feature/iteration-6-3` and
`git pull --ff-only`. There is no new migration or dependency after 6.2.
Restart the backend and frontend using the [existing local instructions](ITERATION_6_1.md#local-update-on-windows).

## Check the integration without credentials

From the repository root with backend dependencies installed, run

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m pytest -q tests/test_zoho_connections.py tests/test_imports.py -k zoho
```

These tests use temporary SQLite workspaces and simulated provider responses.
They cover separate workspaces, owner permissions, incorrect account mappings,
token reuse, expiry, rejected access, a provider change between preview and
confirmation, repeated imports and access failures. They never configure a real bank.

In **Reports & imports → Import statement**, choose **Zoho Books India**.
With no server setup the owner should see setup guidance and local IDs under
**Connection setup**. Managers see owner-only guidance. Switch back to CSV and
preview an existing file. No Zoho credentials are needed for CSV imports.

## Server setup for controlled testing

Only use an authorised Zoho Books India test organisation and an isolated
Arthora workspace. Use the [Zoho Books OAuth guide](https://www.zoho.com/books/api/v3/oauth/)
and request only [ZohoBooks.banking.READ](https://www.zoho.com/books/api/v3/bank-transactions/).
For renewal use the offline grant for your server application. Keep credentials
in the private backend environment or deployment secret store. Do not commit
them or paste them into a browser form, ticket, screenshot or chat.

The [6.1 single-account variables](ITERATION_6_1.md#zoho-books-india) still work
when `ZOHO_CONNECTIONS` is absent. That mode uses manual access-token replacement.
For multiple accounts or renewal, configure the following on the server. The
example uses fictional identifiers and placeholders. Keep the JSON on one line.

```dotenv
ZOHO_CLIENT_ID=REPLACE
ZOHO_CLIENT_SECRET=REPLACE
ZOHO_CONNECTIONS='[{"workspace_id":1,"account_id":2,"organization_id":"123","bank_id":"456","refresh_token":"REPLACE"},{"workspace_id":1,"account_id":3,"organization_id":"123","bank_id":"789","access_token":"REPLACE"}]'
```

- **workspace_id** and **account_id** are positive Arthora numbers from Connection setup.
  Check that each destination belongs to the intended workspace.
- **organization_id** and **bank_id** are quoted numeric IDs from Zoho.
  Verify each pairing against the correct INR bank or cash account.
- Supply exactly one token per entry. For refresh tokens, set the client ID and
  secret of the application used to obtain those grants. Multiple entries can
  share a grant when authorised for the same organisation.
- The list replaces the old configuration. Use `[]` to disable all routes.
  Up to 64 routes are supported. Each local account and each Zoho organisation
  and bank pair must occur only once. Malformed or ambiguous configuration
  disables the connector. CSV remains available.
- Restart the API after changes and choose **Recheck setup**. This reads the
  local configuration and active accounts. Only preview and confirmation
  contact Zoho. No credentials are returned to the browser.
- The [renewal request](https://www.zoho.com/developer/oauth/web-server-apps/refresh-access-token.html)
  goes to the India Accounts endpoint. The server reuses access tokens in memory
  per grant and process. It renews on demand before expiry and retries a rejected
  read once on HTTP 401. An HTTP 403 requires a permissions check. A 429 or
  repeated renewal failure requires waiting before another attempt. Avoid
  restarting multiple workers in a loop. Revoke compromised grants at Zoho.

## Verify with a test organisation

1. Select an account, then choose Today, Last 7 days, Last 30 days or custom
   dates. The inclusive limit is 31 days within that account's history.
2. Preview. Compare the provider's actual deposit and expense with the amounts
   and direction in Arthora. Check that cash has not moved.
3. Switch destinations. Verify that the preview and closing balance are cleared
   and that no entries from the other account are carried over.
4. Preview the intended account again. Only confirm after checking the expected
   balance. Check the account, ledger and Zoho receipt in Import history.
5. Preview the same range again. Previously reconciled movements should be
   recognised. A later change at Zoho should require review.
6. Check a different workspace and a non-owner session. Only an owner can
   preview or confirm, and only for the configured local destination.

The integration reads on demand. No scheduled posting, browser OAuth consent
flow or writes to Zoho are included. Existing [format and volume limits](ITERATION_6_1.md#zoho-books-india)
apply. Live-provider verification remains pending.
