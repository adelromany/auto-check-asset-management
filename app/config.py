"""All environment-based settings. The ONLY place os.getenv is read.

Everything else imports values from here and reads them as module
attributes (never `from app.config import <value>` for anything the app
or tests may need fresh after a reload).
"""

import os
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import make_url

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

APP_NAME = os.getenv("APP_NAME", "HQ Portal")


def _normalize_snipeit_url(raw: str) -> str:
    """Return the Snipe-IT origin; the client appends ``/api/v1/...`` itself.

    Accept a pasted endpoint (``https://host/api/v1/hardware``) so a URL
    copied from a browser or API call does not produce doubled paths.
    """
    url = raw.strip().rstrip("/")
    for suffix in ("/api/v1/hardware", "/api/v1"):
        if url.casefold().endswith(suffix):
            return url[: -len(suffix)].rstrip("/")
    return url


SNIPEIT_URL = _normalize_snipeit_url(
    os.getenv("SNIPEIT_URL", "http://localhost:8081")
)
SNIPEIT_TOKEN = os.getenv("SNIPEIT_TOKEN", "")
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL", "600"))  # 10 min default
APP_HOST = os.getenv("APP_HOST", "localhost:8080")  # e.g. 192.168.1.50:8080

SESSION_SECRET = os.getenv("SESSION_SECRET", "change-me")
HTTPS_ONLY = os.getenv("HTTPS_ONLY", "true") == "true"

AZURE_TENANT_ID = os.getenv("AZURE_TENANT_ID")
AZURE_CLIENT_ID = os.getenv("AZURE_CLIENT_ID")
AZURE_CLIENT_SECRET = os.getenv("AZURE_CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI")

SSO_ENABLED = os.getenv("SSO_ENABLED", "true").strip().lower() == "true"
DEV_USER = {
    "name": os.getenv("DEV_USER_NAME") or "Dev User",
    "email": os.getenv("DEV_USER_EMAIL") or "dev@local",
}

# Read-only clipboard diagnostics page (/diag/clipboard). Off by default.
ENABLE_DIAG = os.getenv("ENABLE_DIAG", "false").strip().lower() == "true"

# Handover portal persistence and Snipe-IT client.
# DATABASE_URL selects the driver: PostgreSQL (asyncpg) in production,
# SQLite (aiosqlite) for development and tests.
DATABASE_URL = os.getenv(
    "DATABASE_URL", "sqlite+aiosqlite:///./data/handover.db"
)
_database_url = make_url(DATABASE_URL)
if (
    _database_url.get_backend_name() == "sqlite"
    and _database_url.database
    and _database_url.database != ":memory:"
    and not Path(_database_url.database).is_absolute()
):
    DATABASE_URL = str(_database_url.set(
        database=str((PROJECT_ROOT / _database_url.database).resolve())
    ))
DOCUMENTS_DIR = os.getenv("DOCUMENTS_DIR", "./data/documents")
if not Path(DOCUMENTS_DIR).is_absolute():
    DOCUMENTS_DIR = str((PROJECT_ROOT / DOCUMENTS_DIR).resolve())
# Optional full path to LibreOffice's soffice(.exe) for the PDF "Print form".
# Empty = look on PATH, then the standard Windows install folders.
SOFFICE_PATH = os.getenv("SOFFICE_PATH", "").strip()
FORMS_DIR = os.getenv("FORMS_DIR", "forms")
if not Path(FORMS_DIR).is_absolute():
    FORMS_DIR = str((PROJECT_ROOT / FORMS_DIR).resolve())
DOCUMENT_MAX_BYTES = int(os.getenv("DOCUMENT_MAX_BYTES", "10485760"))
SNIPEIT_TIMEOUT_SECONDS = float(os.getenv("SNIPEIT_TIMEOUT_SECONDS", "10"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
# Snipe-IT status label names used by V2 maintenance and handover.
SNIPEIT_STATUS_MAINTENANCE = os.getenv("SNIPEIT_STATUS_MAINTENANCE", "Maintenance")
# The Snipe-IT status label a device must have for the handover device-status
# part to pass. Compared case-insensitively.
SNIPEIT_STATUS_READY = os.getenv("SNIPEIT_STATUS_READY", "Ready to deploy")
# Maintenance age thresholds used by the maintenance-only dashboard.
MAINT_WARN_DAYS = int(os.getenv("MAINT_WARN_DAYS", "7"))
MAINT_LATE_DAYS = int(os.getenv("MAINT_LATE_DAYS", "14"))
# VAT added to maintenance prices (EGP); the portal stores before and after tax.
MAINT_VAT_RATE = Decimal(os.getenv("MAINT_VAT_RATE", "0.14"))
STALL_HOURS = int(os.getenv("STALL_HOURS", "24"))
PENDING_USER_CHECK_HOURS = float(os.getenv("PENDING_USER_CHECK_HOURS", "24"))
PENDING_USER_CHECK_ENABLED = os.getenv("PENDING_USER_CHECK_ENABLED", "true").lower() == "true"
REQUIRED_SOFTWARE_IDS = [
    item.strip().casefold()
    for item in os.getenv(
        "REQUIRED_SOFTWARE_IDS", "forticlient,sccm,intune,office2021"
    ).split(",")
    if item.strip()
]

# In-memory rate limits (single process). Counts per client address per rule.
RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
RATE_LIMIT_SUBMIT_PER_WINDOW = int(
    os.getenv("RATE_LIMIT_SUBMIT_PER_WINDOW", "60")
)
RATE_LIMIT_RECIPIENT_SEARCH_PER_WINDOW = int(
    os.getenv("RATE_LIMIT_RECIPIENT_SEARCH_PER_WINDOW", "60")
)
RATE_LIMIT_ACTIVE_PER_WINDOW = int(
    os.getenv("RATE_LIMIT_ACTIVE_PER_WINDOW", "120")
)
