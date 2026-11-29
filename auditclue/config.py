import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

BASE_URL = "https://audit-clue.exe.xyz"
TOKEN = os.getenv("AUDIT_CLUE_TOKEN", "").strip()
DATASET = os.getenv("AUDIT_CLUE_DATASET", "practice").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()
# When set, nothing that spends units or accuses can leave this machine.
READ_ONLY = os.getenv("AUDIT_CLUE_READ_ONLY", "").strip().lower() in ("1", "true", "yes")


def data_dir(dataset: str | None = None) -> Path:
    d = ROOT / "data" / (dataset or DATASET)
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path(dataset: str | None = None) -> Path:
    return data_dir(dataset) / "audit.duckdb"
