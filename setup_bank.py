"""
One-time setup: connect your Revolut account via TrueLayer Open Banking.

Run once:
    python setup_bank.py

A browser window will open for Revolut consent. After authorising, the script
catches the OAuth2 callback automatically and saves your tokens locally.
"""
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

from rich.console import Console
from rich.prompt import Confirm

from src.database import init_db, upsert_account
from src.truelayer_client import TrueLayerClient, REDIRECT_URI

console = Console()
_auth_code: str = None


class _CallbackHandler(BaseHTTPRequestHandler):
    """Minimal HTTP server that captures the OAuth2 ?code= parameter."""

    def do_GET(self):
        global _auth_code
        params = parse_qs(urlparse(self.path).query)
        if "code" in params:
            _auth_code = params["code"][0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(
                b"<html><body style='font-family:sans-serif;padding:40px'>"
                b"<h2>&#10003; Authorisation complete</h2>"
                b"<p>You can close this tab and return to the terminal.</p>"
                b"</body></html>"
            )
        else:
            self.send_response(400)
            self.end_headers()

    def log_message(self, *args):
        pass  # suppress server logs


def _wait_for_code(port: int = 8080) -> str:
    server = HTTPServer(("localhost", port), _CallbackHandler)
    server.handle_request()  # blocks until one request arrives
    server.server_close()
    return _auth_code


def main():
    console.rule("[bold blue]Revolut Account Setup — TrueLayer")
    console.print(
        "\nThis wizard connects your Revolut account via [bold]TrueLayer[/bold],"
        " the official Revolut Open Banking partner in Italy.\n"
        "\nYou need a free TrueLayer developer account:\n"
        "  1. Go to [link]https://console.truelayer.com[/link]\n"
        "  2. Sign up → create a new app\n"
        "  3. In app settings add redirect URI: [bold]http://localhost:8080/callback[/bold]\n"
        "  4. Copy [bold]Client ID[/bold] and [bold]Client Secret[/bold] into your [bold].env[/bold] file\n"
    )

    try:
        client = TrueLayerClient()
    except RuntimeError as e:
        console.print(f"[red]{e}[/red]")
        console.print(
            "Copy [bold].env.example[/bold] to [bold].env[/bold] and fill in your TrueLayer credentials."
        )
        sys.exit(1)

    auth_url = client.build_auth_url()

    console.print("[bold yellow]Opening browser for Revolut consent…[/bold yellow]")
    console.print(f"\nURL: [link={auth_url}]{auth_url}[/link]\n")

    if Confirm.ask("Open in browser now?", default=True):
        webbrowser.open(auth_url)

    console.print(
        "\n[dim]Waiting for authorisation… "
        "(the browser will redirect to localhost:8080/callback)[/dim]"
    )

    code = _wait_for_code()

    if not code:
        console.print("[red]No authorisation code received. Please try again.[/red]")
        sys.exit(1)

    console.print("Exchanging authorisation code for tokens…")
    try:
        client.exchange_code(code)
    except Exception as e:
        console.print(f"[red]Token exchange failed: {e}[/red]")
        sys.exit(1)

    # Fetch and save accounts
    console.print("Fetching linked accounts…")
    try:
        accounts = client.get_accounts()
    except Exception as e:
        console.print(f"[red]Could not fetch accounts: {e}[/red]")
        sys.exit(1)

    if not accounts:
        console.print("[red]No accounts found. Make sure you granted access to Revolut.[/red]")
        sys.exit(1)

    init_db()
    console.print(f"\n[green]Found {len(accounts)} account(s)[/green]")

    for acct in accounts:
        record = {
            "id": acct["account_id"],
            "iban": acct.get("account_number", {}).get("iban", ""),
            "currency": acct.get("currency", ""),
            "name": acct.get("display_name", "Revolut"),
            "institution_id": acct.get("provider", {}).get("provider_id", "revolut"),
        }
        upsert_account(record)
        label = record["iban"] or record["id"]
        console.print(f"  Saved: {label} ({record['currency']})")

    console.rule("[bold green]Setup complete!")
    console.print(
        "\nNext steps:\n"
        "  [bold]python main.py sync[/bold]       — fetch your transactions\n"
        "  [bold]python main.py summary[/bold]     — spending by category\n"
        "  [bold]python main.py dashboard[/bold]   — open web dashboard\n"
    )


if __name__ == "__main__":
    main()
