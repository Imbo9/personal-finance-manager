"""
One-time setup: connect your Revolut personal account via GoCardless Open Banking.

Run this once:
    python setup_bank.py

After authenticating in the browser, your account IDs are stored in .requisition.json
and used by all subsequent sync operations.
"""
import json
import sys
import webbrowser
from pathlib import Path

from rich.console import Console
from rich.prompt import Confirm, IntPrompt, Prompt

from src.database import init_db, upsert_account
from src.gocardless_client import GoCardlessClient

console = Console()
REQUISITION_CACHE = Path(".requisition.json")


def main():
    console.rule("[bold blue]Revolut Account Setup")
    console.print(
        "\nThis wizard connects your personal Revolut account using GoCardless Open Banking.\n"
        "You need a free GoCardless account at [link]https://bankaccountdata.gocardless.com[/link]\n"
        "and API credentials from the GoCardless developer portal.\n"
    )

    try:
        client = GoCardlessClient()
    except RuntimeError as e:
        console.print(f"[red]{e}[/red]")
        console.print("Copy [bold].env.example[/bold] to [bold].env[/bold] and fill in your credentials.")
        sys.exit(1)

    # Country → pick known Revolut institution ID or look it up
    country = Prompt.ask("Your country code (ISO 3166-1 alpha-2)", default="GB").upper()

    # Well-known Revolut institution IDs per country
    REVOLUT_IDS = {
        "GB": "REVOLUT_REVOGB21",
        "IE": "REVOLUT_REVOIE23",
        "LT": "REVOLUT_REVOLT21",
        "PL": "REVOLUT_REVOLPL22",
        "FR": "REVOLUT_REVOFR22",
        "DE": "REVOLUT_REVOДЕ22",
        "ES": "REVOLUT_REVOES22",
        "IT": "REVOLUT_REVOIT22",
        "NL": "REVOLUT_REVONL22",
        "BE": "REVOLUT_REVOBE22",
        "PT": "REVOLUT_REVOPT22",
    }

    if country in REVOLUT_IDS:
        institution_id = REVOLUT_IDS[country]
        console.print(f"Using Revolut institution ID: [green]{institution_id}[/green]")
    else:
        console.print(f"\nFetching institutions for [bold]{country}[/bold]...")
        try:
            institutions = client.get_institutions(country=country)
        except Exception as e:
            console.print(f"[red]Failed to fetch institutions: {e}[/red]")
            sys.exit(1)

        revolut_list = [i for i in institutions if "revolut" in i.get("name", "").lower()]

        if not revolut_list:
            console.print(f"[yellow]No Revolut institution found for '{country}'.[/yellow]\n"
                          "Available institutions (first 15):")
            for inst in institutions[:15]:
                console.print(f"  {inst['id']:40s}  {inst['name']}")
            institution_id = Prompt.ask("\nEnter institution ID manually")
        elif len(revolut_list) == 1:
            institution_id = revolut_list[0]["id"]
            console.print(f"Found: [green]{revolut_list[0]['name']}[/green] ({institution_id})")
        else:
            console.print("\nMultiple Revolut institutions found:")
            for idx, inst in enumerate(revolut_list):
                console.print(f"  [{idx}] {inst['id']}  {inst['name']}")
            choice = IntPrompt.ask("Select", default=0)
            institution_id = revolut_list[choice]["id"]

    # Historical data range — Revolut supports up to 730 days
    days = IntPrompt.ask(
        "\nHow many days of history to request? (Revolut supports up to 730)",
        default=730,
    )
    days = min(max(days, 1), 730)

    # Create agreement
    console.print("\nCreating end-user agreement...")
    try:
        agreement = client.create_agreement(institution_id, max_historical_days=days)
    except Exception as e:
        console.print(f"[red]Failed to create agreement: {e}[/red]")
        sys.exit(1)

    # Create requisition
    console.print("Creating requisition...")
    try:
        requisition = client.create_requisition(institution_id, agreement["id"])
    except Exception as e:
        console.print(f"[red]Failed to create requisition: {e}[/red]")
        sys.exit(1)

    # Persist for future use
    REQUISITION_CACHE.write_text(
        json.dumps({
            "requisition_id": requisition["id"],
            "institution_id": institution_id,
            "agreement_id": agreement["id"],
        }, indent=2)
    )

    # Auth link
    auth_url = requisition["link"]
    console.print(f"\n[bold yellow]Authentication required.[/bold yellow]")
    console.print("Open this URL in your browser and log in to Revolut:\n")
    console.print(f"  [link={auth_url}]{auth_url}[/link]\n")

    if Confirm.ask("Open in browser now?", default=True):
        webbrowser.open(auth_url)

    console.print(
        "\n[dim]Complete the Revolut authentication, then return here and press Enter.[/dim]"
    )
    input()

    # Retrieve linked accounts
    console.print("Retrieving linked accounts...")
    try:
        req_data = client.get_requisition(requisition["id"])
    except Exception as e:
        console.print(f"[red]Failed to retrieve requisition: {e}[/red]")
        sys.exit(1)

    accounts = req_data.get("accounts", [])
    if not accounts:
        console.print(
            "[red]No accounts linked yet.[/red] "
            "Make sure you completed the bank authentication, then run setup again."
        )
        sys.exit(1)

    init_db()
    console.print(f"\n[green]Found {len(accounts)} account(s)[/green]")

    for account_id in accounts:
        try:
            details = client.get_account_details(account_id)
            acct = details.get("account", {})
        except Exception:
            acct = {}

        record = {
            "id": account_id,
            "iban": acct.get("iban", ""),
            "currency": acct.get("currency", ""),
            "name": acct.get("name") or acct.get("ownerName") or "Revolut Account",
            "institution_id": institution_id,
        }
        upsert_account(record)
        label = record["iban"] or account_id
        console.print(f"  Saved: {label} ({record['currency']})")

    console.rule("[bold green]Setup complete!")
    console.print(
        "\nNext steps:\n"
        "  [bold]python main.py sync[/bold]       — fetch your transactions\n"
        "  [bold]python main.py summary[/bold]     — view spending by category\n"
        "  [bold]python main.py dashboard[/bold]   — open web dashboard\n"
    )


if __name__ == "__main__":
    main()
