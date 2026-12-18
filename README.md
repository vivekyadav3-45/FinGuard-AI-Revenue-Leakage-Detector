# FinGuard AI — Complete local full-stack project (v3)
A finance reconciliation and financial intelligence prototype, ready to open in VS Code.
This package upgrades the previous full-stack MVP. It has one integrated Python application, so you do not need a separate frontend or backend terminal.

## Quick start on Windows
1. Extract the ZIP.
2. Install Python 3.10+ (Python 3.12 recommended), including pip.
3. Open the FinGuard-Complete folder in VS Code.
4. Open Terminal > New Terminal and run:
   ```powershell
   .\start.bat
   ```
   The first run creates .venv and downloads open-source dependencies; subsequent runs reuse them.
5. Open http://127.0.0.1:8000.
6. Stop with Ctrl+C.

You can also double-click start.bat in File Explorer. Do not run via Live Server; this version requires its Python API.

### Manual start (Windows PowerShell)
```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```
On Linux/macOS: python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt && .venv/bin/python run.py

## First-time demo
The Demo company loads a synthetic audit automatically. In Data sources, load samples/orders.csv, samples/shipments.csv and samples/remittances.csv. Use 2026-12-18 as the audit date and 7 settlement days. Expected: 66 eligible orders, INR 171,747 expected, INR 153,224 received, INR 17,001 overdue discrepancies, 3 repeated payment IDs.

Create other companies under Companies. Switch company using the selector. Audits are kept independently in data/finguard.db (created automatically). Only the most recent audit per company is saved; the database persists across restarts. Loading Demo replaces the selected company's latest audit with sample data, so export any report you want to retain first.

## What's integrated
- FastAPI API, interactive HTML/CSS/JavaScript dashboard.
- CSV parser and validation in JavaScript, validated authoritative matching in Python.
- Integer-paise accounting: missing and short payments, exact duplicates, mapping conflicts, pending settlements, and downloadable audit reports.
- SQLite database with separate company workspaces, and an optional PostgreSQL adapter.
- Scikit-learn Isolation Forest anomaly ranking, reproducible with random_state=42, minimum 10 overdue eligible records.
- Scikit-learn linear receipt projection on completed delivery-month cohorts, minimum 4 months; not a bank cash flow model.
- Grounded financial Q&A based on the latest audit (rule-based with optional local Ollama explanations).
- API documentation at http://127.0.0.1:8000/docs.

## Project structure
```
FinGuard-Complete/
  start.bat                   # one-command Windows launcher
  run.py                      # starts one local HTTP server
  main.py                     # FastAPI routes
  database.py                 # SQLite/PostgreSQL persistence
  reconciliation.py           # matching rules
  insights.py                 # Isolation Forest, linear regression, grounded assistant
  local_llm.py                # optional Ollama integration
  requirements.txt
  requirements-postgres.txt
  requirements-dev.txt
  dist/
    index.html
    style.css
    app.js
    engine.js                 # CSV parsing & validation, demo data
  samples/
    orders.csv
    shipments.csv
    remittances.csv
  test_backend.py
  test.mjs
```

## Optional: use PostgreSQL instead of SQLite
The default requires no database setup. If you already have PostgreSQL, create a database (e.g. finguard) and a user with permission to create tables. Then from PowerShell:
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-postgres.txt
$env:DATABASE_URL = "postgresql://YOUR_USER:YOUR_PASSWORD@localhost:5432/finguard"
.\.venv\Scripts\python.exe run.py
```
Replace placeholders only on your computer. Do not commit passwords. Tables are created automatically. The PostgreSQL adapter is included but was not live-tested against a PostgreSQL instance in this environment. SQLite is the tested default.

## Optional: local generative AI with Ollama
The default assistant uses verified deterministic responses; the app already includes real ML without an LLM. For optional local LLM explanations, install Ollama separately, download a model that fits your machine, leave Ollama running, and set OLLAMA_MODEL to the installed model name before running the app. The app calls only the local Ollama endpoint at 127.0.0.1:11434. Verified facts are always displayed before any generated wording. The integration falls back to the deterministic answer if unavailable. No paid API or cloud model is required. This optional integration has not been live-tested with an Ollama model.

## Tests
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest -v test_backend
```
Optional browser-engine tests (Node.js 22+): node test.mjs

## Important limitations
This is a local, development-stage full-stack prototype, not a public production SaaS. It binds to localhost, does not implement user authentication, role-based access, encryption at rest, backups, automated bank connections, or payment execution. Do not expose the server publicly or store unauthorized company data. CSV input is INR, one order and one shipment per order, transaction IDs must identify payment lines. The overdue flags are potential discrepancies, not confirmed losses, and the ML flags are unusual patterns, not fraud predictions. Use the sample CSV format when exporting from another system. The receipt projection does not predict actual bank balances or corporate cash flow.

## Version 3 — smart mapping, disputes and live connectors

### Upgrade safely
Stop the old server (Ctrl+C), extract this ZIP into a separate folder, then open the
FinGuard-V3 folder in VS Code. Run .\start.bat. It creates a new virtual environment
and database as needed. To retain old saved company audits, before starting copy
your old FinGuard-Complete/data/finguard.db to the new FinGuard-V3/data/finguard.db
(create the data folder if necessary). Keep the old project as a backup. Do not copy
the .venv folder. If you use PostgreSQL, set the same DATABASE_URL intentionally.

### Smart column mapping
In Data sources, select a CSV in each section. FinGuard proposes source columns
using a local synonym dictionary and fuzzy header similarity. For each required
field, review the suggested source header and example value; select corrections.
For dates choose ISO, DD/MM/YYYY or MM/DD/YYYY. Do not guess the interpretation
of ambiguous dates. Click Confirm & validate on each file. The audit engine refuses
missing IDs, invalid amounts, invalid dates and unsupported statuses; it never invents
financial values. Review all financial column meanings manually before reconciling.
Import samples/messy/orders.csv, shipments.csv and remittances.csv for a mapping
test. With audit date 2026-12-18 and 7 settlement days: expected INR 95,250,
received INR 72,950, potential leakage INR 18,800 and 2 duplicate payment IDs.
The mapping suggestions are local heuristics, not generative AI.

### Dispute center
After running a saved audit, open Dispute center. Select overdue missing or
short-paid orders, type the courier recipient, and generate a draft. Download TXT
or copy it. It uses the saved audit's order ID, AWB, expected amount, received amount,
difference, delivery date and due date. The draft requests investigation rather
than asserting a verified debt. Check fees, refunds and source documents first.
No email, message or platform dispute is sent or filed automatically.

### Live connections
The app includes real read-only requests to Shopify and Shiprocket. No provider
account or API token is required for CSV/demo mode. Tokens are supplied for one
request, not saved in the local database. No external AI service is contacted.
Provider accounts, API scopes, and existing subscriptions are independent of FinGuard.

1. Shopify: use your authorized store's myshopify.com domain and Admin API access
   token with read_orders (older than 60 days needs extended access). Select an
   order creation range (IST) and exact store COD gateway names. Click Fetch Shopify
   data. Requests use Admin GraphQL API 2026-10 with pagination up to 500 orders;
   a larger range is rejected instead of returning incomplete totals. Only INR
   orders with supported payment gateways are imported; mixed/unknown gateways,
   cancelled, test, non-INR and missing IDs are skipped with a warning. Current
   order totals and fulfillment details are not historical settlement snapshots.
   Match the Shopify order name to the courier's IDs. Review excluded rows and
   manually verify refunds, split shipments and COD amount.
2. Shiprocket: first stage 1–50 shipments via Shopify or smart CSV mapping.
   Use an authorized, current Shiprocket token. Click Refresh staged AWBs. The
   connector uses live tracking by AWB and checks matching AWB and delivery status/date.
   Unknown tracking statuses remain pending; missing or ambiguous responses abort
   the whole update. This is tracking, not remittance/settlement data.
3. Upload the actual COD remittance CSV in Data sources. Confirm mapping and validation.
   Review staged sources and provider warnings. Run reconciliation to persist the audit.
   The current dashboard remains unchanged until the audit runs. Shopify fetch clears the
   remittance staging selection to reduce accidental mixing.

Shopify docs: https://shopify.dev/docs/api/admin-graphql/latest/queries/orders
Shopify fulfillment docs: https://shopify.dev/docs/api/admin-graphql/latest/objects/Fulfillment
Shiprocket docs: https://apidocs.shiprocket.in/
Real provider calls are implemented but were not tested with a real merchant account.
Unit tests use mocked provider responses. No scheduled refresh, OAuth app install,
webhooks, or direct courier remittance API in this release. CSV remains the reliable
fallback for unsupported providers or larger data.

### Test version 3
After installing the dev requirements run:
    .\.venv\Scripts\python.exe -m unittest -v test_backend test_v3
Optional Node 22+ tests:
    node test.mjs
    node test_mapping.mjs

The application is local-only and does not provide production SaaS access controls.
