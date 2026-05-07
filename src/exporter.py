"""Export transactions to CSV and JSON files."""
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import config

_FIELDS = [
    "id", "booking_date", "value_date", "amount", "currency",
    "description", "creditor_name", "debtor_name",
    "category", "merchant_name", "transaction_type", "account_id",
]


def _ensure_export_dir() -> Path:
    path = Path(config.EXPORT_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _default_filename(ext: str) -> str:
    return f"transactions_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{ext}"


def export_csv(transactions: List[Dict], filename: str = None) -> str:
    out = _ensure_export_dir() / (filename or _default_filename("csv"))
    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(transactions)
    return str(out)


def export_json(transactions: List[Dict], filename: str = None) -> str:
    out = _ensure_export_dir() / (filename or _default_filename("json"))
    payload = {
        "exported_at": datetime.now().isoformat(),
        "count": len(transactions),
        "transactions": [{k: tx.get(k) for k in _FIELDS} for tx in transactions],
    }
    out.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return str(out)
