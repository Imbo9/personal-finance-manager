"""TrueLayer Data API client — official Revolut partner in Italy."""
import json
import requests
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import config

AUTH_BASE = "https://auth.truelayer.com"
API_BASE = "https://api.truelayer.com/data/v1"
_TOKEN_CACHE = Path(".token_cache.json")
REDIRECT_URI = "http://localhost:8080/callback"


class TrueLayerClient:
    def __init__(self):
        if not config.TRUELAYER_CLIENT_ID or not config.TRUELAYER_CLIENT_SECRET:
            raise RuntimeError(
                "Missing TRUELAYER_CLIENT_ID or TRUELAYER_CLIENT_SECRET in .env"
            )
        self.client_id = config.TRUELAYER_CLIENT_ID
        self.client_secret = config.TRUELAYER_CLIENT_SECRET
        self.access_token = None
        self._load_cached_token()

    # ------------------------------------------------------------------
    # Token management
    # ------------------------------------------------------------------

    def _load_cached_token(self):
        if _TOKEN_CACHE.exists():
            cached = json.loads(_TOKEN_CACHE.read_text())
            expires_at = datetime.fromisoformat(cached["expires_at"])
            if expires_at > datetime.now():
                self.access_token = cached["access_token"]
                return
            if self._do_refresh(cached.get("refresh_token", "")):
                return
        # No valid token — user must run setup_bank.py

    def _do_refresh(self, refresh_token: str) -> bool:
        if not refresh_token:
            return False
        try:
            resp = requests.post(
                f"{AUTH_BASE}/connect/token",
                data={
                    "grant_type": "refresh_token",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "refresh_token": refresh_token,
                },
                timeout=30,
            )
            resp.raise_for_status()
            self._save_token(resp.json())
            return True
        except Exception:
            return False

    def exchange_code(self, code: str):
        """Exchange the OAuth2 authorization code for access + refresh tokens."""
        resp = requests.post(
            f"{AUTH_BASE}/connect/token",
            data={
                "grant_type": "authorization_code",
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "code": code,
                "redirect_uri": REDIRECT_URI,
            },
            timeout=30,
        )
        resp.raise_for_status()
        self._save_token(resp.json())

    def _save_token(self, data: dict):
        expires_at = datetime.now() + timedelta(seconds=data.get("expires_in", 3600) - 60)
        _TOKEN_CACHE.write_text(json.dumps({
            "access_token": data["access_token"],
            "refresh_token": data.get("refresh_token", ""),
            "expires_at": expires_at.isoformat(),
        }))
        self.access_token = data["access_token"]

    def is_authenticated(self) -> bool:
        return self.access_token is not None

    def build_auth_url(self) -> str:
        """Build the consent URL to open in the browser."""
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "scope": "accounts transactions balance offline_access",
            "redirect_uri": REDIRECT_URI,
            "providers": "it-ob-all",  # all Italian Open Banking providers incl. Revolut
        }
        return f"{AUTH_BASE}/?{urlencode(params)}"

    # ------------------------------------------------------------------
    # API calls
    # ------------------------------------------------------------------

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.access_token}"}

    def _get(self, path: str, params: dict = None) -> dict:
        resp = requests.get(
            f"{API_BASE}{path}", headers=self._headers(), params=params, timeout=30
        )
        resp.raise_for_status()
        return resp.json()

    def get_accounts(self) -> list:
        return self._get("/accounts").get("results", [])

    def get_balance(self, account_id: str) -> dict:
        results = self._get(f"/accounts/{account_id}/balance").get("results", [])
        return results[0] if results else {}

    def get_transactions(
        self, account_id: str, date_from: str = None, date_to: str = None
    ) -> list:
        params = {}
        if date_from:
            params["from"] = f"{date_from}T00:00:00Z"
        if date_to:
            params["to"] = f"{date_to}T23:59:59Z"
        return self._get(f"/accounts/{account_id}/transactions", params=params).get("results", [])
