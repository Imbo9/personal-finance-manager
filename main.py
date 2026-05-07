"""
Personal Finance Manager — CLI entry point.

Usage:
    python main.py sync [DAYS]       Sync transactions from Revolut (default: 90 days)
    python main.py show [N]          Show last N transactions (default: 20)
    python main.py summary           Spending summary by category
    python main.py export [csv|json] Export all transactions
    python main.py dashboard         Launch Streamlit web dashboard
    python main.py recategorize      Re-run auto-categorization on all transactions
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from rich.console import Console
from rich.progress import track
from rich.table import Table

console = Console()
REQUISITION_CACHE = Path(".requisition.json")


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_sync(days: int = 90):
    from src.database import init_db, upsert_account, upsert_transactions
    from src.categorizer import categorize
    from src.gocardless_client import GoCardlessClient

    init_db()

    if not REQUISITION_CACHE.exists():
        console.print("[red]No bank connection found.[/red] Run: [bold]python setup_bank.py[/bold]")
        sys.exit(1)

    cache = json.loads(REQUISITION_CACHE.read_text())

    try:
        client = GoCardlessClient()
    except RuntimeError as e:
        console.print(f"[red]{e}[/red]")
        sys.exit(1)

    req_data = client.get_requisition(cache["requisition_id"])
    accounts = req_data.get("accounts", [])

    if not accounts:
        console.print("[red]No accounts in requisition.[/red] Run setup_bank.py again.")
        sys.exit(1)

    date_from = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    total = 0

    for account_id in accounts:
        console.print(f"\nSyncing account [bold]{account_id}[/bold]…")

        # Refresh account record
        try:
            details = client.get_account_details(account_id)
            acct = details.get("account", {})
            upsert_account({
                "id": account_id,
                "iban": acct.get("iban", ""),
                "currency": acct.get("currency", ""),
                "name": acct.get("name") or acct.get("ownerName") or "Revolut",
                "institution_id": cache["institution_id"],
            })
        except Exception as e:
            console.print(f"  [yellow]Could not refresh account details: {e}[/yellow]")

        try:
            data = client.get_transactions(account_id, date_from=date_from)
        except Exception as e:
            console.print(f"  [red]Failed to fetch transactions: {e}[/red]")
            continue

        booked = data.get("transactions", {}).get("booked", [])
        pending = data.get("transactions", {}).get("pending", [])
        all_tx = booked + pending

        rows = []
        for tx in track(all_tx, description=f"  Processing {len(all_tx)} transactions…"):
            tx_amount = tx.get("transactionAmount", {})
            amount = float(tx_amount.get("amount", 0))
            currency = tx_amount.get("currency", "")
            description = (
                tx.get("remittanceInformationUnstructured")
                or tx.get("remittanceInformationUnstructuredArray", [None])[0]
                or tx.get("remittanceInformationStructured")
                or tx.get("additionalInformation")
                or ""
            )
            creditor_name = tx.get("creditorName", "")
            debtor_name = tx.get("debtorName", "")
            merchant_name = tx.get("merchantName") or creditor_name

            # Stable ID: prefer the bank's ID, fall back to a deterministic composite
            tx_id = (
                tx.get("transactionId")
                or tx.get("internalTransactionId")
                or f"{account_id}_{tx.get('bookingDate', '')}_{amount}_{hash(description) & 0xFFFFFF}"
            )

            rows.append({
                "id": tx_id,
                "account_id": account_id,
                "booking_date": tx.get("bookingDate") or tx.get("valueDate", ""),
                "value_date": tx.get("valueDate", ""),
                "amount": amount,
                "currency": currency,
                "description": description,
                "creditor_name": creditor_name,
                "debtor_name": debtor_name,
                "category": categorize(description, creditor_name, amount),
                "merchant_name": merchant_name,
                "transaction_type": "credit" if amount > 0 else "debit",
                "raw_json": json.dumps(tx),
            })

        synced = upsert_transactions(rows)
        total += synced
        console.print(f"  [green]{synced} transactions stored[/green]")

    console.print(f"\n[bold green]Done — {total} transactions synced.[/bold green]")


def cmd_show(limit: int = 20, category: str = None):
    from src.database import get_transactions, init_db

    init_db()
    txs = get_transactions(category=category, limit=limit)

    if not txs:
        console.print("[yellow]No transactions found.[/yellow] Run: [bold]python main.py sync[/bold]")
        return

    table = Table(title=f"Last {limit} Transactions", show_header=True, header_style="bold")
    table.add_column("Date", style="dim", no_wrap=True)
    table.add_column("Amount", justify="right", no_wrap=True)
    table.add_column("CCY", width=4)
    table.add_column("Description", max_width=45)
    table.add_column("Category", style="cyan")

    for tx in txs:
        amt = tx["amount"]
        color = "green" if amt > 0 else "red"
        desc = tx.get("description") or tx.get("creditor_name") or tx.get("debtor_name") or ""
        table.add_row(
            tx.get("booking_date", ""),
            f"[{color}]{amt:+.2f}[/{color}]",
            tx.get("currency", ""),
            desc[:45],
            tx.get("category", ""),
        )

    console.print(table)


def cmd_summary(date_from: str = None, date_to: str = None):
    from src.database import get_summary_by_category, init_db

    init_db()
    rows = get_summary_by_category(date_from=date_from, date_to=date_to)

    if not rows:
        console.print("[yellow]No data.[/yellow] Run: [bold]python main.py sync[/bold]")
        return

    table = Table(title="Spending by Category", show_header=True, header_style="bold")
    table.add_column("Category", style="cyan")
    table.add_column("Transactions", justify="right")
    table.add_column("Spent", justify="right", style="red")
    table.add_column("Income", justify="right", style="green")

    for row in rows:
        table.add_row(
            row["category"],
            str(row["count"]),
            f"{abs(row['total_spent']):,.2f}",
            f"{row['total_income']:,.2f}",
        )

    console.print(table)


def cmd_export(fmt: str = "csv"):
    from src.database import get_transactions, init_db
    from src.exporter import export_csv, export_json

    init_db()
    txs = get_transactions()

    if not txs:
        console.print("[yellow]No transactions to export.[/yellow]")
        return

    if fmt == "json":
        path = export_json(txs)
    else:
        path = export_csv(txs)

    console.print(f"[green]Exported {len(txs)} transactions → {path}[/green]")


def cmd_recategorize():
    from src.database import _connect, init_db
    from src.categorizer import categorize

    init_db()
    conn = _connect()
    rows = conn.execute("SELECT id, description, creditor_name, amount FROM transactions").fetchall()
    for row in track(rows, description="Re-categorizing…"):
        cat = categorize(row["description"] or "", row["creditor_name"] or "", row["amount"])
        conn.execute("UPDATE transactions SET category = ? WHERE id = ?", (cat, row["id"]))
    conn.commit()
    conn.close()
    console.print(f"[green]Re-categorized {len(rows)} transactions.[/green]")


def cmd_dashboard():
    subprocess.run(["streamlit", "run", "src/dashboard.py"], check=True)


def cmd_help():
    console.print(
        "\n[bold]Personal Finance Manager[/bold] — Revolut transaction automation\n"
        "\n[bold]Commands:[/bold]"
        "\n  [cyan]python setup_bank.py[/cyan]            One-time: connect your Revolut account"
        "\n  [cyan]python main.py sync [DAYS][/cyan]      Fetch transactions (default 90 days)"
        "\n  [cyan]python main.py show [N][/cyan]         Print last N transactions (default 20)"
        "\n  [cyan]python main.py summary[/cyan]          Spending by category"
        "\n  [cyan]python main.py export [csv|json][/cyan] Export all data"
        "\n  [cyan]python main.py recategorize[/cyan]     Re-run auto-categorization"
        "\n  [cyan]python main.py dashboard[/cyan]        Launch Streamlit web UI"
    )


COMMANDS = {
    "sync":         lambda: cmd_sync(int(sys.argv[2]) if len(sys.argv) > 2 else 90),
    "show":         lambda: cmd_show(int(sys.argv[2]) if len(sys.argv) > 2 else 20),
    "summary":      cmd_summary,
    "export":       lambda: cmd_export(sys.argv[2] if len(sys.argv) > 2 else "csv"),
    "recategorize": cmd_recategorize,
    "dashboard":    cmd_dashboard,
    "help":         cmd_help,
}

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd in COMMANDS:
        COMMANDS[cmd]()
    else:
        console.print(f"[red]Unknown command: {cmd}[/red]")
        cmd_help()
        sys.exit(1)
