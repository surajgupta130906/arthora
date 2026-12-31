"""Create a fictional QA workspace through Arthora's local HTTP API.

Run from the repository root: python scripts/seed_test_workspace.py
Only standard-library modules are required. Each run creates a fresh workspace.
"""
import argparse
import time
import csv
import io
import json
import secrets
import sys
from datetime import date, timedelta, datetime
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CUSTOMERS = ("Ganga Retail", "Magadh Traders", "Mithila Distributors")
TX_FIELDS = ("account_id", "transaction_type", "category", "amount", "transaction_date", "description")


class Client:
    def __init__(self, port):
        self.base = f"http://127.0.0.1:{port}/api/v1"
        self.token = ""

    def request(self, method, path, body=None, expected=200):
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        request = Request(self.base + path, method=method, headers=headers,
                          data=json.dumps(body).encode("utf-8") if body is not None else None)
        try:
            with urlopen(request, timeout=120) as response:
                status, raw = response.status, response.read()
        except HTTPError as error:
            status, raw = error.code, error.read()
        except URLError as error:
            raise RuntimeError(f"Cannot reach local backend at {self.base}: {error.reason}") from error
        if status != expected:
            raise RuntimeError(f"{method} {path}: expected HTTP {expected}, got {status}: "
                               + raw.decode("utf-8", errors="replace")[:600])
        return json.loads(raw) if raw else None


def csv_text(rows, fields=TX_FIELDS):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def assert_amount(data, key, expected):
    if Decimal(str(data[key])) != Decimal(str(expected)):
        raise RuntimeError(f"Check failed: {key}: expected {expected}, received {data[key]}")


def seed(api, output_dir, minimal=False):
    suffix = datetime.now().strftime("%Y%m%d%H%M%S") + "-" + secrets.token_hex(3)
    email = f"arthora.qa.{suffix}@example.com"
    password = secrets.token_urlsafe(18) + "Qa1!"
    business = "QA | Nalanda Office Supplies | " + suffix
    print("\nCreating a new, fictional QA workspace on the LOCAL backend.", flush=True)
    api.request("POST", "/auth/register", {
        "email": email, "password": password, "full_name": "QA Business Owner",
        "organization_name": business,
    }, 201)
    # Consume the real development mailbox code. No verification bypass or SMTP needed.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from read_local_mail import read
    for attempt in range(50):
        try:
            code = read(email, "verify")
            if code:
                break
        except FileNotFoundError:
            pass
        time.sleep(0.1)
    else:
        raise RuntimeError("Use a local development API with AUTH_MAIL_MODE=local.")
    api.token = api.request("POST", "/auth/login", {
        "email":email, "password":password, "email_code":code
    })["access_token"]
    # Print immediately so a partially seeded workspace remains accessible.
    print(f"Email:    {email}\nPassword: {password}\nBusiness: {business}\n", flush=True)
    identity = api.request("GET", "/auth/me")
    org = identity["workspaces"][0]["id"]
    base = f"/workspaces/{org}"
    today = date.fromisoformat(api.request("GET", base + "/dashboard")["period_end"])
    day = lambda offset: (today + timedelta(days=offset)).isoformat()
    output = output_dir / suffix
    output.mkdir(parents=True, exist_ok=False)

    accounts = []
    for name, kind, opening in [
        ("Current account", "bank", 50000 if minimal else 20000),
        ("Cash counter", "cash", 5000),
    ]:
        payload = {"name": name, "account_type": kind, "opening_balance": opening,
                   "opening_date": day(-380), "is_active": True}
        record = api.request("POST", base + "/accounts", payload, 201)
        accounts.append({"id": record["id"], **payload})
    bank, cash = [row["id"] for row in accounts]
    transactions = []

    def tx(account, direction, category, amount, offset, note):
        transactions.append({"account_id": account, "transaction_type": direction,
                             "category": category, "amount": amount,
                             "transaction_date": day(offset), "description": note})

    payments = []
    if not minimal:
        # 72 settled historical invoices, 24 per customer. Dates are all older
        # than the last-30-days dashboard period. Each has a matching ledger
        # receipt; related stock and operating expenses leave exactly Rs 30,000.
        for i in range(72):
            customer = i % 3
            cycle = i // 3
            issued = -360 + 4 * i
            due = issued + 14
            late = (cycle % 5 == 0 if customer == 0
                    else cycle % 2 == 0 if customer == 1
                    else cycle % 5 != 0)
            delay = (3 + cycle % 5 + 4 * customer) if late else -(cycle % 3)
            received = due + delay
            amount = 12000 + ((i * 1739) % 22000)
            invoice = f"HIST-{i + 1:03d}"
            payments.append({"source_name": CUSTOMERS[customer], "source_type": "invoice",
                             "amount": amount, "issued_date": day(issued), "due_date": day(due),
                             "expected_date": day(due), "received_date": day(received),
                             "status": "received", "notes": invoice})
            stock_cost = amount * 3 // 4
            retained = 417 if i < 48 else 416
            tx(bank, "inflow", "Customer receipt", amount, received, invoice + " receipt")
            tx(bank, "outflow", "Inventory", stock_cost, received, invoice + " stock")
            tx(bank, "outflow", "Operating costs", amount - stock_cost - retained,
               received, invoice + " operating costs")

    # These fifteen transactions have net inflow Rs 15,000.
    for account, direction, category, amount, offset, note in [
        (bank, "inflow", "Sales", 65000, -25, "Wholesale stationery"),
        (bank, "inflow", "Customer receipt", 40000, -12, "Office supply receipt"),
        (cash, "inflow", "Sales", 15000, -18, "Counter sales"),
        (cash, "inflow", "Sales", 10000, -4, "Counter sales"),
        (bank, "outflow", "Rent", 20000, -26, "Shop rent"),
        (bank, "outflow", "Inventory", 45000, -19, "Stock purchase"),
        (bank, "outflow", "Salaries", 25000, -9, "Staff wages"),
        (bank, "outflow", "Transport", 1200, -28, "Delivery"),
        (bank, "outflow", "Transport", 1400, -24, "Delivery"),
        (bank, "outflow", "Transport", 1300, -20, "Delivery"),
        (bank, "outflow", "Transport", 1500, -16, "Delivery"),
        (bank, "outflow", "Transport", 1600, -11, "Delivery"),
        (bank, "outflow", "Transport", 10000, -6, "Exceptional freight"),
        (cash, "outflow", "Utilities", 5000, -7, "Electricity paid"),
        (cash, "outflow", "Marketing", 3000, -2, "Local promotion"),
    ]:
        tx(account, direction, category, amount, offset, note)

    for customer, amount, due, status, note in [
        (CUSTOMERS[0], 100000, 5, "pending", "QA-PENDING-01"),
        (CUSTOMERS[1], 80000, 12, "pending", "QA-PENDING-02"),
        (CUSTOMERS[2], 60000, 18, "pending", "QA-PENDING-03"),
        ("Koshi Retail", 40000, 50, "pending", "QA-NEW-CUSTOMER"),
        ("Cancelled order", 35000, 10, "cancelled", "QA-CANCELLED"),
    ]:
        payments.append({"source_name": customer, "source_type": "invoice", "amount": amount,
                         "issued_date": day(-5), "due_date": day(due), "expected_date": day(due),
                         "received_date": None, "status": status, "notes": note})
    budgets = [
        {"name": name, "category": category, "planned_amount": amount,
         "due_date": day(offset), "priority": priority, "is_recurring": recurring, "status": status}
        for name, category, amount, offset, priority, recurring, status in [
            ("Supplier payment", "Inventory", 50000, 3, "critical", False, "planned"),
            ("Staff wages", "Salaries", 80000, 8, "critical", False, "planned"),
            ("Utility bill", "Utilities", 30000, 15, "high", True, "planned"),
            ("Stock replenishment", "Inventory", 70000, 21, "high", False, "planned"),
            ("Advertising campaign", "Marketing", 30000, 30, "optional", False, "planned"),
            ("Supplier instalment", "Inventory", 20000, 45, "normal", False, "planned"),
            ("Electricity already paid", "Utilities", 5000, -7, "high", False, "paid"),
            ("Cancelled promotion", "Marketing", 12000, 14, "optional", False, "cancelled"),
        ]
    ]

    # Real account IDs are used, so files can be imported in this workspace.
    imported_csv = csv_text(transactions)
    imported = api.request("POST", base + "/transactions/import", {"csv_text": imported_csv})
    assert_amount(imported, "imported", len(transactions))
    print(f"Imported {len(transactions)} ledger transactions.", flush=True)
    payment_records = []
    for payload in payments:
        record = api.request("POST", base + "/expected-payments", {**payload, "already_recorded": payload["status"] == "received"}, 201)
        payment_records.append({"id": record["id"], **payload})
    budget_records = []
    for payload in budgets:
        record = api.request("POST", base + "/budgets", {**payload, "already_recorded": payload["status"] == "paid"}, 201)
        budget_records.append({"id": record["id"], **payload})
    print(f"Created {len(payments)} customer payments and {len(budgets)} budgets/bills.", flush=True)

    dashboard = api.request("GET", base + "/dashboard")
    for field, amount in {"available_cash": 70000, "total_inflow": 130000,
                          "total_outflow": 115000, "net_cash_flow": 15000,
                          "expected_inflow": 280000, "planned_expenses": 280000,
                          "projected_balance": 70000, "transaction_count": len(transactions)}.items():
        assert_amount(dashboard, field, amount)
    balances = {a["name"]: Decimal(str(a["balance"])) for a in dashboard["accounts"]}
    if balances != {"Current account": Decimal(48000), "Cash counter": Decimal(22000)}:
        raise RuntimeError(f"Unexpected account balances: {balances}")
    forecast = api.request("GET", base + "/forecast")
    for field, amount in {"opening_balance": 70000, "closing_balance": 70000,
                          "minimum_balance": 20000, "maximum_funding_gap": 0}.items():
        assert_amount(forecast, field, amount)
    pending = {p["source_name"]: p["id"] for p in payment_records if p["status"] == "pending"}
    single = api.request("POST", base + "/simulate-delays", {"delays": [
        {"payment_id": pending[CUSTOMERS[0]], "delay_days": 15},
    ]})
    assert_amount(single, "additional_funding_gap", 60000)
    assert_amount(single["scenario"], "closing_balance", 70000)
    if single["scenario"]["first_shortage_date"] != day(8):
        raise RuntimeError("Single-delay shortage date does not match expected result")
    scenario = api.request("POST", base + "/simulate-delays", {"delays": [
        {"payment_id": pending[CUSTOMERS[0]], "delay_days": 15},
        {"payment_id": pending[CUSTOMERS[1]], "delay_days": 15},
    ]})
    assert_amount(scenario, "additional_funding_gap", 90000)
    assert_amount(scenario["scenario"], "minimum_balance", -90000)
    assert_amount(scenario["scenario"], "closing_balance", 70000)
    if scenario["scenario"]["first_shortage_date"] != day(8):
        raise RuntimeError("Scenario shortage date does not match expected result")
    proposal = scenario["planning"]["options"][0]
    if (proposal["kind"] != "collect" or proposal["event_id"] != pending[CUSTOMERS[0]]
            or proposal["remaining_gap"] != 0 or proposal["closing_balance"] != 70000
            or proposal["instalments"] != [{"date": day(8), "amount": 60000}, {"date": day(15), "amount": 30000}]):
        raise RuntimeError("Unexpected staged payment comparison")
    analytics = api.request("GET", base + "/analytics")
    if not any(a["category"] == "Transport" and a["amount"] == 10000 for a in analytics["anomalies"]):
        raise RuntimeError("Expected transport anomaly missing")
    risk = api.request("GET", base + "/risk-intelligence")
    expected_status = "insufficient_data" if minimal else "estimated"
    if risk["status"] != expected_status:
        raise RuntimeError(f"Expected risk status {expected_status}: {risk}")
    if not minimal and (len(risk["payments"]) != 4 or
                        not 0 <= risk["liquidity"]["shortfall_probability"] <= 1):
        raise RuntimeError("Unexpected risk analysis result")

    # Regression check for simultaneous delays, also available without ML.
    cases = risk["joint"]["cases"]
    pair = cases["pair"]
    assert_amount(pair, "peak_gap", 90000)
    assert_amount(cases["severe"], "peak_gap", 210000)
    if [m["payment_id"] for m in pair["moves"]] != [pending[name] for name in CUSTOMERS[:2]]:
        raise RuntimeError("Unexpected overlapping payment pair")
    if [b["name"] for b in pair["affected"]] != ["Staff wages", "Utility bill"]:
        raise RuntimeError("Unexpected bill impact")
    if len(pair["plans"]) != 2 or ("estimated" in cases) == minimal:
        raise RuntimeError("Unexpected combined delay plans")
    for plan in pair["plans"]:
        assert_amount(plan, "total", 90000)
        assert_amount(plan, "remaining_gap", 0)
        assert_amount(plan, "closing_balance", 70000)

    # Export both reference data and separate files for positive/negative UI tests.
    (output / "transactions_already_imported.csv").write_text(imported_csv, encoding="utf-8-sig", newline="")
    for filename, rows in [
        ("accounts_reference.csv", accounts),
        ("payments_reference.csv", payment_records),
        ("budgets_reference.csv", budget_records),
    ]:
        (output / filename).write_text(csv_text(rows, tuple(rows[0])), encoding="utf-8-sig", newline="")
    extra = {"account_id": bank, "transaction_type": "inflow", "category": "Sales",
             "amount": 1000, "transaction_date": day(-1), "description": "QA extra receipt"}
    invalid = [{**extra, "description": "QA atomic first row"},
               {**extra, "transaction_date": day(2), "description": "QA future date"}]
    # Check that both rejected imports leave the original dataset intact.
    api.request("POST", base + "/transactions/import", {"csv_text": imported_csv}, expected=409)
    api.request("POST", base + "/transactions/import", {"csv_text": csv_text(invalid)}, expected=422)
    after = api.request("GET", base + "/dashboard")
    assert_amount(after, "transaction_count", len(transactions))
    assert_amount(after, "available_cash", 70000)
    after_forecast = api.request("GET", base + "/forecast")
    if after_forecast != forecast:
        raise RuntimeError("The original forecast changed during a hypothetical scenario")
    (output / "transactions_valid_extra.csv").write_text(csv_text([extra]), encoding="utf-8-sig", newline="")
    (output / "transactions_invalid_batch.csv").write_text(csv_text(invalid), encoding="utf-8-sig", newline="")
    manifest = {"business": business, "email": email, "workspace_id": org, "as_of": today.isoformat(),
                "minimal": minimal, "dashboard": dashboard, "forecast": forecast,
                "single_delay": single, "double_delay": scenario, "analytics": analytics, "risk": risk}
    (output / "verified_results.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    api.request("POST", "/auth/logout", expected=204)
    print("\nPASS: dashboard totals, forecast, both delay scenarios, CSV rejection, anomaly and risk API checks.")
    print(f"Reference data and API results: {output}")
    print("Sign in through the Arthora frontend with the generated credentials above.")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000, help="Local FastAPI port")
    parser.add_argument("--minimal", action="store_true", help="Skip dated invoice history to test insufficient data")
    parser.add_argument("--output-dir", type=Path, default=Path.home() / "Arthora-Test-Data")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")
    try:
        seed(Client(args.port), args.output_dir, args.minimal)
    except (RuntimeError, OSError, KeyError, ValueError) as error:
        print(f"QA setup stopped: {error}", file=sys.stderr)
        print("If an account was created, use those credentials to inspect the partial dataset.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
