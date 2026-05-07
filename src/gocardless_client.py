"""GoCardless Bank Account Data API client (formerly Nordigen)."""
import json
import requests
from datetime import datetime, timedelta
from pathlib import Path

import config

BASE_URL = "https://bankaccountdata.gocardless.com/api/v2"
_TOKEN_CACHE = Path(".token_cache.json")


class GoCardlessClient:
    def __init__(self):
        if not config.GOCARDLESS_SECRET_ID or not config.GOCARDLESS_SECRET_KEY:
            raise RuntimeError(
                "Missing GOCARDLESS_SECRET_ID or GOCARDLESS_SECRET_KEY in .env"
            )
        self.secret_id = config.GOCARDLESS_SECRET_ID
        self.secret_key = config.GOCARDLESS_SECRET_KEY
        self.access_token = None
        self._load_or_refresh_token()

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    def _load_or_refresh_token(self):
        if _TOKEN_CACHE.exists():
            cached = json.loads(_TOKEN_CACHE.read_text())
            # Use cached access token if still valid
            access_expires_at = datetime.fromisoformat(cached["access_expires_at"])
            if access_expires_at > datetime.now():
                self.access_token = cached["access"]
                return
            # Access expired — use refresh token if still valid
            refresh_expires_at = datetime.fromisoformat(cached["refresh_expires_at"])
            if refresh_expires_at > datetime.now():
                if self._do_refresh(cached["refresh"]):
                    return
        # No valid cache — get brand new tokens
        self._get_new_token()

    def _get_new_token(self):
        """Step 1: exchange secret_id/secret_key for a long-lived refresh token."""
        resp = requests.post(
            f"{BASE_URL}/token/new/",
            json={"secret_id": self.secret_id, "secret_key": self.secret_key},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        refresh_token = data["refresh"]
        refresh_expires_in = data.get("refresh_expires", 2592000)
        # Step 2: immediately exchange for an access token
        self._do_refresh(refresh_token, refresh_expires_in=refresh_expires_in)

    def _do_refresh(self, refresh_token: str, refresh_expires_in: int = None) -> bool:
        """Exchange a refresh token for a new access token."""
        try:
            resp = requests.post(
                f"{BASE_URL}/token/refresh/",
                json={"refresh": refresh_token},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            self.access_token = data["access"]
            access_expires_in = data.get("access_expires", 86400)
            self._save_token_cache(
                access=data["access"],
                refresh=refresh_token,
                access_expires_in=access_expires_in,
                refresh_expires_in=refresh_expires_in or 2592000,
            )
            return True
        except Exception:
            return False

    def _save_token_cache(
        self, access: str, refresh: str, access_expires_in: int, refresh_expires_in: int
    ):
        now = datetime.now()
        _TOKEN_CACHE.write_text(json.dumps({
            "access": access,
            "refresh": refresh,
            "access_expires_at": (now + timedelta(seconds=access_expires_in - 60)).isoformat(),
            "refresh_expires_at": (now + timedelta(seconds=refresh_expires_in - 60)).isoformat(),
        }))

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.access_token}", "Content-Type": "application/json"}

    def _get(self, path: str, params: dict = None) -> dict:
        resp = requests.get(f"{BASE_URL}{path}", headers=self._headers(), params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def _post(self, path: str, body: dict) -> dict:
        resp = requests.post(f"{BASE_URL}{path}", headers=self._headers(), json=body, timeout=30)
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------
    # Institutions
    # ------------------------------------------------------------------

    def get_institutions(self, country: str = "GB") -> list:
        return self._get("/institutions/", params={"country": country})

    # ------------------------------------------------------------------
    # Agreements & Requisitions
    # ------------------------------------------------------------------

    def create_agreement(self, institution_id: str, max_historical_days: int = 90) -> dict:
        return self._post("/agreements/enduser/", {
            "institution_id": institution_id,
            "max_historical_days": max_historical_days,
            "access_valid_for_days": 90,
            "access_scope": ["balances", "details", "transactions"],
        })

    def create_requisition(
        self,
        institution_id: str,
        agreement_id: str,
        redirect_uri: str = "http://localhost:8080/callback",
    ) -> dict:
        return self._post("/requisitions/", {
            "redirect": redirect_uri,
            "institution_id": institution_id,
            "agreement": agreement_id,
            "reference": f"pfm-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            "user_language": "EN",
        })

    def get_requisition(self, requisition_id: str) -> dict:
        return self._get(f"/requisitions/{requisition_id}/")

    # ------------------------------------------------------------------
    # Accounts
    # ------------------------------------------------------------------

    def get_account_details(self, account_id: str) -> dict:
        return self._get(f"/accounts/{account_id}/details/")

    def get_account_balances(self, account_id: str) -> dict:
        return self._get(f"/accounts/{account_id}/balances/")

    def get_transactions(
        self, account_id: str, date_from: str = None, date_to: str = None
    ) -> dict:
        params = {}
        if date_from:
            params["date_from"] = date_from
        if date_to:
            params["date_to"] = date_to
        return self._get(f"/accounts/{account_id}/transactions/", params=params)
