# Development checkpoint

## Scope and timing
See REQUIREMENTS.md. Preferred completion as early as feasible, with 31 December
2026 as a target and a one-week buffer. No requirements are removed for the date.
College alignment is deferred. No production deployment has been changed.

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
1. Implement settlement-to-ledger reconciliation and prevent duplicate posting.
2. Implement monthly recurrence schedules and horizon-aware forecasts.
3. Complete budget variance, analytics UI, alerts and downloadable reports.
4. Implement constrained payment prioritization and mitigation comparisons.
5. Add durable model training/version registry, calibration, independent testing,
   scheduled inference, monitoring and representative data validation.
6. Complete accounting connectors with secure credential handling.
7. Harden authentication, rate limiting, session cleanup and production security.
8. Run MySQL integration, browser end-to-end and deployment tests; document
   setup, operating limits and recovery procedures.

Do not deploy or apply migrations to the existing hosted database without
reviewing the target and migration plan. Rotate exposed credentials from the
original tracked examples and remove them from the remote history as appropriate.
