# personal-finance-manager

Automate personal finance tracking by pulling all transactions from your **Revolut personal account** via the GoCardless Open Banking API.

## Features

- Fetch all Revolut transactions automatically (up to 90 days free, 730 days on paid tier)
- Store in a local SQLite database — no cloud, no third-party data sharing beyond GoCardless
- Auto-categorize transactions (Food, Transport, Shopping, Entertainment, …)
- Export to CSV or JSON
- Streamlit web dashboard with charts, filters, and download buttons

## Quick start

### 1. Prerequisites

- Python 3.11+
- Free GoCardless account → [bankaccountdata.gocardless.com](https://bankaccountdata.gocardless.com/overview/)
  - Create an account, go to **User secrets**, generate a `secret_id` and `secret_key`

### 2. Install

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Configure

```bash
cp .env.example .env
# Edit .env and fill in your GoCardless credentials
```

### 4. Connect your Revolut account (one time)

```bash
python setup_bank.py
```

This opens a GoCardless consent page. Log in with your Revolut credentials, grant read-only access, then return to the terminal.

### 5. Sync transactions

```bash
python main.py sync          # last 90 days
python main.py sync 180      # last 180 days
```

### 6. Explore

```bash
python main.py show          # last 20 transactions in terminal
python main.py summary       # spending by category
python main.py export csv    # data/exports/transactions_<timestamp>.csv
python main.py export json   # data/exports/transactions_<timestamp>.json
python main.py dashboard     # Streamlit web UI at http://localhost:8501
```

## CLI reference

| Command | Description |
|---|---|
| `python setup_bank.py` | One-time OAuth setup |
| `python main.py sync [DAYS]` | Fetch transactions (default 90) |
| `python main.py show [N]` | Print last N rows |
| `python main.py summary` | Category breakdown |
| `python main.py export [csv\|json]` | Export data |
| `python main.py recategorize` | Re-run auto-categorization |
| `python main.py dashboard` | Launch web UI |

## Automating syncs

Add a cron job to keep the database fresh:

```cron
# Sync every day at 8am
0 8 * * * cd /path/to/personal-finance-manager && .venv/bin/python main.py sync
```

## Architecture

```
setup_bank.py           One-time OAuth consent flow
main.py                 CLI entry point
config.py               Env-var configuration
src/
  gocardless_client.py  GoCardless API + token management
  database.py           SQLite persistence
  categorizer.py        Rule-based auto-categorization
  exporter.py           CSV / JSON export
  dashboard.py          Streamlit web UI
data/
  transactions.db       Local SQLite database (gitignored)
  exports/              Exported files (gitignored)
```

## Privacy

All data stays on your machine. GoCardless acts as the Open Banking middleware (regulated, PSD2-compliant). No credentials are ever stored — only read-only transaction access is granted.
