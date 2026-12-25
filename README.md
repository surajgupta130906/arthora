# Arthora

Independent SME cash-flow and working-capital intelligence platform.

The current local development checkpoint is documented in
[docs/PROJECT_STATE.md](docs/PROJECT_STATE.md). Full scope is in
[docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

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

## Earlier preview notes

## Development Status

🚧 **Active Development — v0.1.0 Preview**

Arthora is a working capital and cash flow intelligence platform designed to help small and medium-sized businesses anticipate financial shortages, evaluate payment delays and make informed financial decisions.

The current release demonstrates cash flow forecasting, budget visualization and multiple-payment delay simulations using fictional business data.

Upcoming releases will introduce enhanced user interfaces, business workspace management, secure authentication, historical data analysis and predictive financial intelligence.
