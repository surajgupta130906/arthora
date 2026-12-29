# Arthora requirements

Arthora is an independent SME cash-flow and working-capital intelligence product.
All requirements remain in scope. College project alignment is deferred.

## Product
- Secure accounts, revocable sessions, business workspaces and role-based access.
- Accounts, transactions, categories, validated CSV import and reconciliation.
- Customer invoices, expected receipts, supplier payables and settlement tracking.
- Recurring monthly and one-time budgets, actual-versus-budget and available-versus-expected funds.
- Cash-flow forecasts for 7, 30 and 60 days, shortage timing and funding gaps.
- Multiple delayed receipts, affected downstream obligations and scenario comparison.
- Explainable payment prioritization and mitigation recommendations respecting constraints and user approval.
- Spending trends, budget variance, customer behavior, anomaly detection and alerts.
- Data cleaning, feature engineering, historical aggregation and reproducible training.
- Payment-delay classification and delay estimation, cash forecasting and liquidity-risk modeling.
- Time-based evaluation, baseline comparison, uncertainty, model versioning and monitoring.
- Exportable reports and accounting integration interfaces and connectors.
- Responsive light and dark UI, interactive charts and an isolated fictional public demo.
- Automated tests, secure configuration, deployment, monitoring and documentation.

## Visual design
Dark navy and white/blue themes share a blue and teal identity. Use amber for
possible shortfalls and attention, keeping red for urgent issues, negative
balances and destructive actions. Pair colour with text and icons.
Charts support readable labels and selection.

## Acceptance
Financial balances reconcile to the ledger without double-counting settlements.
Workspace data is isolated. Scenarios explain affected commitments and assumptions.
Predictive outputs identify insufficient data and compare against baselines.
Models are validated on representative time-separated data before production use.
The deployed application and demo pass end-to-end checks.
