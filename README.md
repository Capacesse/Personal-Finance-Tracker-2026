# 💳 Personal Finance Tracker

> A local, automated data pipeline and interactive dashboard for tracking and analysing DBS/POSB bank transactions — built with Python, Pandas, SQLite, and Streamlit.

**Live demo:** [julius-finance-tracker.streamlit.app](https://julius-finance-tracker.streamlit.app/) (sample data only)

[![Tests](https://github.com/Capacesse/Personal-Finance-Tracker-2026/actions/workflows/tests.yml/badge.svg)](https://github.com/Capacesse/Personal-Finance-Tracker-2026/actions/workflows/tests.yml)
[![Live demo](https://github.com/Capacesse/Personal-Finance-Tracker-2026/actions/workflows/live-demo.yml/badge.svg)](https://github.com/Capacesse/Personal-Finance-Tracker-2026/actions/workflows/live-demo.yml)

![Dashboard Overview](assets/dashboard_kpis.png)

---

## The Problem

DBS iBanking exports are raw, noisy CSV files. Every card transaction description looks like this:

```
GRAB* GPC-000000000000 SI SGP 25MAR 5264-7110-0000-0000 0000
```

Manually cleaning, deduplicating, and categorising months of transactions is tedious, error-prone, and doesn't scale. Existing budgeting apps either require sharing your banking credentials or don't support local Singapore bank formats.

---

## The Solution

A fully local, privacy-first pipeline that:

1. **Ingests** your raw DBS CSV export
2. **Cleans** terminal noise, hex codes, and card reference numbers via regex
3. **Categorises** every transaction using a 5-tier confidence system
4. **Stores** everything in a normalised SQLite database
5. **Visualises** your spending in an interactive Streamlit dashboard
6. **Sets and tracks** monthly budget limits via an interactive UI that writes directly to the SQLite database

No credentials shared. When you run it locally, your data never leaves your machine, and card numbers are masked on screen and in exports. The hosted demo uses made-up sample data only, and every visitor works on their own copy of it.

---

## Architecture

### Extract & Transform (`core/transformer.py`)

Raw DBS descriptions contain significant terminal noise. The transformer strips it systematically before any categorisation occurs:

| Raw DBS Description                                       | After Cleaning    |
| --------------------------------------------------------- | ----------------- |
| `GRAB* GPC-000000000000 SI SGP 25MAR 5264-7110-0000-0000` | `GRAB`            |
| `GOOGLE*YOUTUBEPREMIUM G. SGP 30NOV 5264-7110-0000-0000`  | `YOUTUBE PREMIUM` |
| `FP*FOOD PANDA SINGAPORE SGP 22APR 5264-7110-0000-0000`   | `FOOD PANDA`      |
| `AMZNPRIMESG MEMBERSHI SI SGP 22APR 5264-7110-0000-0000`  | `AMAZON PRIME`    |

Cleaning pipeline (applied in order):

- Strip country, date and card number from the end: `SI SGP 25MAR 5264-...` → gone
- Strip Grab reference codes (GPC-XXXXXXXXXX)
- Strip `*` reference suffixes (MERCHANT*REF123 → MERCHANT)
- Strip reference numbers that change with every payment (`SPOTIFY P1D2E3F4` → `SPOTIFY`)
- Strip `FP` prefix (FoodPanda transactions)
- Strip trailing lone initials (`G.`) and country suffixes (`SG`)
- Apply canonical alias map (`FAIRPRICE XTRA` → `FAIRPRICE`)

Each transaction also receives a SHA-256 deduplication hash so re-importing the same CSV never creates duplicate rows.

---

### The Categorisation Engine (`core/categoriser.py`)

A 5-tier confidence system assigns every transaction a budget category. Higher tiers take precedence over lower ones:

| Tier   | Signal                           | Example                                                |
| ------ | -------------------------------- | ------------------------------------------------------ |
| **1a** | Cash withdrawal code             | `AWL`, `WDL`, `ATM` → `Cash Withdrawals`               |
| **1b** | Bidirectional code + amount sign | `ICT` positive → `Income` / negative → `PayNow & FAST` |
| **2**  | High-signal DBS transaction code | `IBG` salary credit → `Income`                         |
| **3**  | Merchant keyword match           | `"spotify"` in description → `Subscriptions`           |
| **4**  | Generic code fallback            | `POS` at unknown merchant → `Shopping`                 |
| **5**  | Default                          | → `Uncategorised`                                      |

The engine is seeded with all **928 official DBS/POSB transaction codes**, cross-referenced against a custom keyword map of 80+ Singapore merchants across 12 categories.

**Why no bare `"grab"` keyword?** DBS uses identical description formats for both GrabFood and Grab rides (`GRAB* GPC-XXXXXXXXX SI SGP`). A bare substring match would incorrectly collapse both into one category. The engine instead treats unresolvable ambiguous transactions as `Transport` (the safer default) while preserving `"grab food"` and `"grabfood"` as specific Food & Drink matches.

---

### Load & Store (`core/loader.py` + `core/schema.sql`)

Data is stored in a **Third Normal Form (3NF)** SQLite schema:

```
Categories ──< Merchants ──< Transactions >── TransactionCodes
```

- `Categories` — budget categories (Food & Drink, Transport, etc.)
- `Merchants` — canonical merchant names, each linked to one category, and whether you chose it yourself
- `TransactionCodes` — all 928 DBS codes with their category mappings
- `Transactions` — one row per transaction, with a `UNIQUE` hash constraint
- `Budgets` — your monthly limit per category
- `v_transactions_full` — pre-joined view for your own queries

---

### Visualise (`app.py` + `dashboard/`)

The dashboard package is fully modular — each file has a single responsibility:

```
dashboard/
├── data.py      # All DB queries and DataFrame aggregations
├── demo.py      # An own copy of the data for every visitor of the public demo
├── editing.py   # Editable tables that keep unsaved changes
├── filters.py   # Sidebar UI → FilterState dataclass
├── charts.py    # Pure functions: DataFrame in, Plotly figure out
├── kpis.py      # KPI metric row
├── style.py     # Corrections to Streamlit's look, so that everyone can read the page
└── tables.py    # Transaction log and uncategorised review
```

`app.py` is the orchestrator — it wires the modules together with no business logic of its own.

![Transaction Log](assets/dashboard_transactionlog.png)

---

## Tech Stack

| Layer                     | Technology                                  |
| ------------------------- | ------------------------------------------- |
| Data ingestion & cleaning | Python 3.13, Pandas                         |
| Storage                   | SQLite (via `sqlite3`)                      |
| Categorisation            | Python (regex, dict-based keyword matching) |
| Visualisation             | Streamlit, Plotly                           |
| Unit tests                | pytest                                      |
| Browser tests             | Playwright (TypeScript)                     |
| Continuous integration    | GitHub Actions                              |
| Version control           | Git / GitHub                                |

---

## Quickstart

### 1. Clone the repository

```bash
git clone https://github.com/Capacesse/Personal-Finance-Tracker-2026.git
cd Personal-Finance-Tracker-2026
```

### 2. Create and activate a virtual environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS / Linux
python -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Try it with the sample data

```bash
streamlit run app.py
```

On first run there is no database, so the app builds one from `bank_export_sample.csv` (13 made-up transactions). You can explore the dashboard straight away, then follow the next steps to load your own data.

### 5. Add your bank export

Download from DBS iBanking:

> **My Accounts → Transaction History → Download → CSV**

⚠️ Always choose **CSV** format — the Excel export omits the `Transaction Code` column, which the categorisation engine depends on.

Save as `bank_export.csv` in the project root. See `bank_export_sample.csv` for the expected column format:

```
Transaction Date, Description, Withdrawal Amount, Deposit Amount, Transaction Code
```

### 6. Run the ETL pipeline

```bash
# First run — replaces the sample data with your own
python etl.py --csv bank_export.csv --reset

# Subsequent runs — appends new transactions, skips duplicates
python etl.py --csv bank_export.csv
```

`--reset` starts again from that one file. The categories and budgets you have set in the dashboard are kept.

### 7. Launch the dashboard

```bash
streamlit run app.py
```

### 8. Put a demo online (optional)

To host the app for others on Streamlit Community Cloud, add this line to the app's secrets:

```toml
PUBLIC_DEMO = "1"
```

Every visitor then works on their own copy of the sample data, which is deleted after the visit. Leave the line out when you use the app yourself, or your data will not be kept.

---

## Testing

The project has two automated test suites, both run by GitHub Actions on every push.

| Suite | Tool | Tests | What it checks |
| ----- | ---- | ----- | -------------- |
| Unit | pytest | 252 | Date parsing, amount signs, merchant cleaning, the categorisation tiers, deduplication, database totals, filter and budget logic, uploads, first-run setup, the command line, the whole page without a browser, and ten years of data |
| Browser | Playwright (TypeScript) | 43 | The running dashboard in Chromium: KPI values, chart labels and order, sidebar filters, search, CSV export, category editing, statement upload, budget editor, two visitors at once, the page on a phone, and accessibility (with axe) |

```bash
# Unit tests
pip install -r requirements-dev.txt
pytest

# Browser tests (starts the app itself, on a throwaway database)
cd e2e
npm install
npx playwright install chromium
npx playwright test
```

Testing has uncovered 56 defects so far, and all are fixed. Each has a regression test, checked by putting the defect back and confirming that the test fails. See [TESTING.md](TESTING.md) for the test approach, the defect log, and what is not covered.

34 of the defects were found in an experiment that used this app: [Can you rely on AI-written tests?](https://github.com/Capacesse/AI-Test-Evaluation-2026)

---

## Project Structure

```
Personal-Finance-Tracker-2026/
│
├── core/                               # Shared business logic
│   ├── categoriser.py                  # 5-tier confidence system + 80+ keyword map
│   ├── transformer.py                  # Regex cleaning, date parsing, hash generation
│   ├── loader.py                       # Schema init, code seeding, dedup insertion
│   ├── bootstrap.py                    # First-run demo database from the sample CSV
│   └── schema.sql                      # SQLite DDL (tables, indexes, view)
│
├── dashboard/                          # Modular dashboard package
│   ├── data.py                         # DB queries and aggregations
│   ├── demo.py                         # An own copy of the data for every demo visitor
│   ├── editing.py                      # Editable tables that keep unsaved changes
│   ├── filters.py                      # Sidebar → FilterState
│   ├── charts.py                       # Pure Plotly figure factory
│   ├── kpis.py                         # KPI metric row
│   ├── style.py                        # Darker text, and figures that are never cut off
│   └── tables.py                       # Transaction log + uncategorised review
│
├── tests/                              # pytest unit tests
│
├── e2e/                                # Playwright browser tests (TypeScript)
│   ├── tests/                          # Spec files, run in file-name order
│   ├── pages/dashboard.ts              # Page object: all selectors live here
│   ├── fixtures/                       # CSV files uploaded by the tests
│   ├── live/                           # Check on the public demo
│   ├── playwright.config.ts
│   └── playwright.live.config.ts       # Settings for live/
│
├── .github/workflows/
│   ├── tests.yml                       # CI: runs both suites on every push
│   └── live-demo.yml                   # Opens the public demo every six hours
│
├── assets/                             # Screenshots for README
│
├── app.py                              # Streamlit dashboard entry point
├── etl.py                              # CLI pipeline entry point
├── transaction_codes_loader.py         # DBS code reference seeder
│
├── DBS Transaction Codes & Descriptions.txt
├── bank_export_sample.csv
├── requirements.txt
├── requirements-dev.txt
├── TESTING.md
├── MILESTONES.md
└── README.md
```

---

## Privacy

Your financial data is **never committed to this repository**. The `.gitignore` excludes:

```
bank_export.csv    # your real transaction data
temp_upload.csv    # legacy temp file from older versions
*.db               # the SQLite database
.env               # secrets and API keys
.streamlit/secrets.toml
```

---

## Roadmap

See [MILESTONES.md](MILESTONES.md) for the full project roadmap and current progress.

---

## Requirements

- Python 3.11+ (tested on 3.13)
- Exact package versions are pinned in `requirements.txt`
- Node.js 20+ for the browser tests only
