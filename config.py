import os
from dotenv import load_dotenv

load_dotenv()

TRUELAYER_CLIENT_ID = os.getenv("TRUELAYER_CLIENT_ID")
TRUELAYER_CLIENT_SECRET = os.getenv("TRUELAYER_CLIENT_SECRET")
DB_PATH = os.getenv("DB_PATH", "data/transactions.db")
EXPORT_DIR = os.getenv("EXPORT_DIR", "data/exports")
