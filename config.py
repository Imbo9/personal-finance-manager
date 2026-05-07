import os
from dotenv import load_dotenv

load_dotenv()

GOCARDLESS_SECRET_ID = os.getenv("GOCARDLESS_SECRET_ID")
GOCARDLESS_SECRET_KEY = os.getenv("GOCARDLESS_SECRET_KEY")
DB_PATH = os.getenv("DB_PATH", "data/transactions.db")
EXPORT_DIR = os.getenv("EXPORT_DIR", "data/exports")
