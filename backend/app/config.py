"""Central configuration for RuralFin AI (env-driven, zero hardcoded secrets)."""
from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # ruralfin-ai/
BACKEND_DIR = Path(__file__).resolve().parent.parent      # ruralfin-ai/backend/

load_dotenv(BASE_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")

APP_NAME = os.getenv("APP_NAME", "RuralFin AI")
APP_ENV = os.getenv("APP_ENV", "development")

DATA_DIR = BASE_DIR / "data"
KB_DIR = DATA_DIR / "knowledge_base"
SYNTHETIC_DOCS_DIR = DATA_DIR / "synthetic_docs"
UPLOADS_DIR = DATA_DIR / "uploads"
REPORTS_DIR = DATA_DIR / "reports"
LEXICON_PATH = DATA_DIR / "lexicons" / "te_en_terms.json"
EVAL_DIR = BASE_DIR / "eval"
EVAL_REPORTS_DIR = EVAL_DIR / "reports"

for _d in (UPLOADS_DIR, REPORTS_DIR, SYNTHETIC_DOCS_DIR, EVAL_REPORTS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

DEFAULT_DB_PATH = BACKEND_DIR / "ruralfin.db"
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH.as_posix()}")

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

OCR_ENGINE = os.getenv("OCR_ENGINE", "auto")
MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "15"))
MAX_UPLOAD_SIZE_BYTES = MAX_UPLOAD_SIZE_MB * 1024 * 1024

MASK_SENSITIVE_IDENTIFIERS = os.getenv("MASK_SENSITIVE_IDENTIFIERS", "true").lower() == "true"
SYNTHETIC_DATA_ONLY = True  # Enforced permanently in this workbench

CORS_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if o.strip()
]

ALLOWED_UPLOAD_EXTENSIONS = {
    ".pdf", ".jpg", ".jpeg", ".png", ".webp",
    ".csv", ".txt", ".doc", ".docx", ".xls", ".xlsx",
}

CATEGORIES = [
    "BUSINESS_REVENUE",
    "AGRICULTURE_OR_LIVELIHOOD_RECEIPT",
    "FAMILY_OR_OWN_TRANSFER",
    "SUBSIDY_OR_BENEFIT",
    "LOAN_OR_ADVANCE",
    "ASSET_SALE",
    "EXPENSE",
    "UNKNOWN",
]

NON_BUSINESS_INFLOW_CATEGORIES = {
    "FAMILY_OR_OWN_TRANSFER",
    "SUBSIDY_OR_BENEFIT",
    "LOAN_OR_ADVANCE",
    "ASSET_SALE",
}

DOCUMENT_TYPES = [
    "bank_statement",
    "passbook",
    "cashbook",
    "upi_summary",
    "invoice",
    "agricultural_receipt",
    "dairy_receipt",
    "subsidy_record",
    "loan_record",
    "asset_sale_document",
    "handwritten_note",
    "unknown_document",
]

SAFETY_BANNER = "SIMULATED ENVIRONMENT – FICTIONAL DATA ONLY"
REPORT_DISCLAIMER = (
    "This report organises and analyses fictional financial evidence for officer review. "
    "It is not a credit assessment or lending recommendation. "
    "RuralFin AI does not calculate credit scores, predict defaults, decide repayment capacity, "
    "recommend loan amounts, or approve/reject loan applications."
)
SCENARIO_BANNER = "UNVERIFIED SCENARIO – NOT A CONFIRMED FINANCIAL FACT"
