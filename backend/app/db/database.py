"""SQLite relational database layer for RuralFin AI (22+ normalized tables, foreign keys ON).

All monetary columns store exact decimal strings (e.g. '12500.00') alongside integer paise
where helpful for indexing, and every calculation reads via Python Decimal.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator

from app.config import DATABASE_URL, DEFAULT_DB_PATH


def get_db_path() -> Path:
    if DATABASE_URL.startswith("sqlite:///"):
        raw = DATABASE_URL.replace("sqlite:///", "", 1)
        return Path(raw)
    return DEFAULT_DB_PATH


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def connect_db() -> sqlite3.Connection:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def get_conn() -> Generator[sqlite3.Connection, None, None]:
    conn = connect_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def loads(value: str | None, fallback: Any = None) -> Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return fallback


SCHEMA_SQL = """
-- 1. Borrowers
CREATE TABLE IF NOT EXISTS borrowers (
    borrower_id             TEXT PRIMARY KEY,
    name                    TEXT NOT NULL,
    contact_identifier      TEXT NOT NULL DEFAULT 'XXXX-0000',
    village                 TEXT NOT NULL DEFAULT '',
    district                TEXT NOT NULL DEFAULT '',
    state                   TEXT NOT NULL DEFAULT 'Andhra Pradesh',
    occupation              TEXT NOT NULL,
    activity_type           TEXT NOT NULL,
    agriculture_activity    TEXT NOT NULL DEFAULT '',
    dairy_activity          TEXT NOT NULL DEFAULT '',
    operating_period        TEXT NOT NULL DEFAULT '',
    declared_activities     TEXT NOT NULL DEFAULT '[]',
    record_period_start     TEXT NOT NULL DEFAULT '',
    record_period_end       TEXT NOT NULL DEFAULT '',
    declared_monthly_inflow TEXT,
    officer_remarks         TEXT NOT NULL DEFAULT '',
    case_status             TEXT NOT NULL DEFAULT 'NEW',
    -- NEW | INTAKE | PROCESSING | REVIEW_REQUIRED | CONFIRMED | ARCHIVED
    last_processing_status  TEXT NOT NULL DEFAULT 'PENDING',
    confirmed_by            TEXT,
    confirmed_at            TEXT,
    is_synthetic            INTEGER NOT NULL DEFAULT 1 CHECK (is_synthetic = 1),
    is_archived             INTEGER NOT NULL DEFAULT 0,
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

-- 2. Documents
CREATE TABLE IF NOT EXISTS documents (
    document_id             TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    original_filename       TEXT NOT NULL,
    stored_path             TEXT NOT NULL,
    file_ext                TEXT NOT NULL,
    mime_type               TEXT NOT NULL DEFAULT 'application/octet-stream',
    file_size_bytes         INTEGER NOT NULL DEFAULT 0,
    document_category       TEXT NOT NULL DEFAULT 'unknown_document',
    officer_category_override TEXT,
    processing_status       TEXT NOT NULL DEFAULT 'UPLOADED',
    -- UPLOADED | EXTRACTED | NEEDS_REVIEW | APPROVED | UNREADABLE | FAILED
    ocr_engine_used         TEXT NOT NULL DEFAULT '',
    ocr_confidence          REAL,
    language_detected       TEXT NOT NULL DEFAULT 'en',
    page_count              INTEGER NOT NULL DEFAULT 1,
    source_metadata_json    TEXT NOT NULL DEFAULT '{}',
    error_message           TEXT,
    uploaded_at             TEXT NOT NULL,
    processed_at            TEXT
);

-- 3. Document Pages
CREATE TABLE IF NOT EXISTS document_pages (
    page_id                 TEXT PRIMARY KEY,
    document_id             TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    page_number             INTEGER NOT NULL,
    image_path              TEXT,
    preprocessed_path       TEXT,
    width                   INTEGER,
    height                  INTEGER,
    ocr_confidence          REAL,
    readability_status      TEXT NOT NULL DEFAULT 'OK',
    created_at              TEXT NOT NULL
);

-- 4. Extracted Text (Original preserved verbatim + corrected value separate)
CREATE TABLE IF NOT EXISTS extracted_text (
    text_id                 TEXT PRIMARY KEY,
    document_id             TEXT NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
    page_id                 TEXT REFERENCES document_pages(page_id) ON DELETE SET NULL,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    line_ref                TEXT NOT NULL DEFAULT 'line:1',
    original_text           TEXT NOT NULL,
    corrected_text          TEXT,
    detected_language       TEXT NOT NULL DEFAULT 'en',
    normalised_english      TEXT NOT NULL DEFAULT '',
    bbox_json               TEXT,
    confidence              REAL NOT NULL DEFAULT 1.0,
    is_handwritten          INTEGER NOT NULL DEFAULT 0,
    is_corrected            INTEGER NOT NULL DEFAULT 0,
    created_at              TEXT NOT NULL
);

-- 5. Transactions (Source values preserved immutably)
CREATE TABLE IF NOT EXISTS transactions (
    transaction_id          TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    document_id             TEXT REFERENCES documents(document_id) ON DELETE SET NULL,
    page_number             INTEGER NOT NULL DEFAULT 1,
    source_ref              TEXT NOT NULL DEFAULT '',
    original_description    TEXT NOT NULL,
    corrected_description   TEXT,
    normalised_description  TEXT NOT NULL DEFAULT '',
    detected_language       TEXT NOT NULL DEFAULT 'en',
    raw_date_text           TEXT NOT NULL DEFAULT '',
    txn_date                TEXT,
    month_key               TEXT,
    raw_amount_text         TEXT NOT NULL DEFAULT '',
    amount_decimal          TEXT,
    direction               TEXT NOT NULL DEFAULT 'UNKNOWN',
    -- INFLOW | OUTFLOW | UNKNOWN
    reference_id            TEXT NOT NULL DEFAULT '',
    masked_account_ref      TEXT NOT NULL DEFAULT '',
    counterparty            TEXT NOT NULL DEFAULT '',
    is_own_account_hint     INTEGER NOT NULL DEFAULT 0,
    is_handwritten          INTEGER NOT NULL DEFAULT 0,
    extraction_confidence   REAL NOT NULL DEFAULT 1.0,
    validation_warnings     TEXT NOT NULL DEFAULT '[]',
    category                TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (category IN (
        'BUSINESS_REVENUE',
        'AGRICULTURE_OR_LIVELIHOOD_RECEIPT',
        'FAMILY_OR_OWN_TRANSFER',
        'SUBSIDY_OR_BENEFIT',
        'LOAN_OR_ADVANCE',
        'ASSET_SALE',
        'EXPENSE',
        'UNKNOWN'
    )),
    classification_confidence REAL NOT NULL DEFAULT 0.0,
    classification_explanation TEXT NOT NULL DEFAULT '',
    seasonality_tag         TEXT,
    citation_refs_json      TEXT NOT NULL DEFAULT '[]',
    review_status           TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    -- AUTO_CLASSIFIED | PENDING_REVIEW | CONFIRMED | OVERRIDDEN | UNREADABLE
    duplicate_state         TEXT NOT NULL DEFAULT 'UNIQUE',
    -- UNIQUE | EXACT_DUPLICATE | PROBABLE_DUPLICATE | UNCONFIRMED_REVIEW_REQUIRED | EXCLUDED_DUPLICATE
    is_excluded_from_totals INTEGER NOT NULL DEFAULT 0,
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

-- 6. Transaction Categories History (AI + Officer overrides)
CREATE TABLE IF NOT EXISTS transaction_categories (
    cat_history_id          TEXT PRIMARY KEY,
    transaction_id          TEXT NOT NULL REFERENCES transactions(transaction_id) ON DELETE CASCADE,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    category                TEXT NOT NULL,
    confidence              REAL,
    explanation             TEXT NOT NULL,
    kb_citations_json       TEXT NOT NULL DEFAULT '[]',
    actor_type              TEXT NOT NULL, -- AGENT_B | OFFICER
    actor_id                TEXT NOT NULL,
    override_reason         TEXT,
    created_at              TEXT NOT NULL
);

-- 7. Duplicate Matches (3 states: EXACT_DUPLICATE, PROBABLE_DUPLICATE, UNCONFIRMED_REVIEW_REQUIRED)
CREATE TABLE IF NOT EXISTS duplicate_matches (
    match_id                TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    primary_transaction_id  TEXT NOT NULL REFERENCES transactions(transaction_id) ON DELETE CASCADE,
    candidate_transaction_id TEXT NOT NULL REFERENCES transactions(transaction_id) ON DELETE CASCADE,
    match_state             TEXT NOT NULL CHECK (match_state IN (
        'EXACT_DUPLICATE', 'PROBABLE_DUPLICATE', 'UNCONFIRMED_REVIEW_REQUIRED'
    )),
    match_kind              TEXT NOT NULL DEFAULT 'CROSS_SOURCE_DUPLICATE',
    -- CROSS_SOURCE_DUPLICATE | REPEATED_UPI_REF | SPLIT_INSTALMENT | REPEATED_DESCRIPTION
    similarity_score        REAL NOT NULL,
    matching_reason         TEXT NOT NULL,
    evidence_json           TEXT NOT NULL DEFAULT '{}',
    officer_decision        TEXT NOT NULL DEFAULT 'PENDING',
    -- PENDING | CONFIRMED_DUPLICATE | SEPARATE_TRANSACTIONS | KEEP_FOR_REVIEW | REJECTED_MATCH
    decision_note           TEXT,
    decided_by              TEXT,
    decided_at              TEXT,
    created_at              TEXT NOT NULL
);

-- 8. Transfer Matches (Own-account & inter-account transfers)
CREATE TABLE IF NOT EXISTS transfer_matches (
    transfer_id             TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    source_transaction_id   TEXT NOT NULL REFERENCES transactions(transaction_id) ON DELETE CASCADE,
    counter_transaction_id  TEXT REFERENCES transactions(transaction_id) ON DELETE SET NULL,
    transfer_type           TEXT NOT NULL DEFAULT 'OWN_ACCOUNT_TRANSFER',
    -- OWN_ACCOUNT_TRANSFER | INTER_ACCOUNT_TRANSFER | FAMILY_SUPPORT
    confidence              REAL NOT NULL DEFAULT 0.8,
    reason                  TEXT NOT NULL,
    officer_decision        TEXT NOT NULL DEFAULT 'PENDING',
    -- PENDING | CONFIRMED_TRANSFER | NOT_TRANSFER | KEEP_FOR_REVIEW
    decision_note           TEXT,
    decided_by              TEXT,
    decided_at              TEXT,
    created_at              TEXT NOT NULL
);

-- 9. Monthly Cashflow (Deterministic Decimal snapshots)
CREATE TABLE IF NOT EXISTS monthly_cashflow (
    cashflow_id             TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    month_key               TEXT NOT NULL,
    is_missing_month        INTEGER NOT NULL DEFAULT 0,
    total_inflow            TEXT NOT NULL DEFAULT '0.00',
    total_outflow           TEXT NOT NULL DEFAULT '0.00',
    net_observed_movement   TEXT NOT NULL DEFAULT '0.00',
    business_revenue        TEXT NOT NULL DEFAULT '0.00',
    agri_livelihood         TEXT NOT NULL DEFAULT '0.00',
    family_own_transfer     TEXT NOT NULL DEFAULT '0.00',
    subsidy_benefit         TEXT NOT NULL DEFAULT '0.00',
    loan_advance            TEXT NOT NULL DEFAULT '0.00',
    asset_sale              TEXT NOT NULL DEFAULT '0.00',
    expense_total           TEXT NOT NULL DEFAULT '0.00',
    unknown_amount          TEXT NOT NULL DEFAULT '0.00',
    transaction_count       INTEGER NOT NULL DEFAULT 0,
    excluded_dup_count      INTEGER NOT NULL DEFAULT 0,
    contributing_txn_ids    TEXT NOT NULL DEFAULT '[]',
    computed_at             TEXT NOT NULL,
    UNIQUE(borrower_id, month_key)
);

-- 10. Seasonal Patterns
CREATE TABLE IF NOT EXISTS seasonal_patterns (
    pattern_id              TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    pattern_label           TEXT NOT NULL,
    -- OBSERVED_RECURRING_PATTERN | POSSIBLE_SEASONAL_PATTERN | EXCEPTIONAL_ONE_TIME_RECEIPT | INSUFFICIENT_EVIDENCE
    pattern_category        TEXT NOT NULL,
    -- DAIRY | CROP_CYCLE | HARVEST | FESTIVAL | BUSINESS_CYCLE | ASSET_EVENT | NON_BUSINESS
    title                   TEXT NOT NULL,
    description             TEXT NOT NULL,
    months_json             TEXT NOT NULL DEFAULT '[]',
    total_amount            TEXT NOT NULL DEFAULT '0.00',
    transaction_ids_json    TEXT NOT NULL DEFAULT '[]',
    caveat                  TEXT NOT NULL DEFAULT 'Observed historical pattern only; not guaranteed future income.',
    computed_at             TEXT NOT NULL
);

-- 11. Business Activity Profiles
CREATE TABLE IF NOT EXISTS business_profiles (
    profile_id              TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL UNIQUE REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    enterprise_type         TEXT NOT NULL DEFAULT '',
    declared_occupation     TEXT NOT NULL DEFAULT '',
    operating_period        TEXT NOT NULL DEFAULT '',
    major_receipt_sources   TEXT NOT NULL DEFAULT '[]',
    recurring_expenses      TEXT NOT NULL DEFAULT '[]',
    customer_references     TEXT NOT NULL DEFAULT '[]',
    supplier_references     TEXT NOT NULL DEFAULT '[]',
    asset_evidence          TEXT NOT NULL DEFAULT '[]',
    seasonal_summary        TEXT NOT NULL DEFAULT '',
    document_coverage_json  TEXT NOT NULL DEFAULT '{}',
    activity_comparison_json TEXT NOT NULL DEFAULT '[]',
    narrative_summary       TEXT NOT NULL DEFAULT '',
    generated_at            TEXT NOT NULL
);

-- 12. Evidence Gaps
CREATE TABLE IF NOT EXISTS evidence_gaps (
    gap_id                  TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    gap_type                TEXT NOT NULL,
    severity                TEXT NOT NULL CHECK (severity IN ('HIGH', 'MEDIUM', 'LOW')),
    description             TEXT NOT NULL,
    suggested_clarification TEXT NOT NULL DEFAULT '',
    document_id             TEXT REFERENCES documents(document_id) ON DELETE SET NULL,
    transaction_id          TEXT REFERENCES transactions(transaction_id) ON DELETE SET NULL,
    month_key               TEXT,
    review_status           TEXT NOT NULL DEFAULT 'OPEN',
    -- OPEN | REVIEWED | CLARIFICATION_REQUESTED | RESOLVED | KEPT_UNRESOLVED
    officer_remarks         TEXT,
    resolved_by             TEXT,
    identified_at           TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

-- 13. Officer Questions
CREATE TABLE IF NOT EXISTS officer_questions (
    question_id             TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    question_text           TEXT NOT NULL,
    reason_for_asking       TEXT NOT NULL,
    uncertainty_reason      TEXT NOT NULL DEFAULT '',
    topic                   TEXT NOT NULL DEFAULT 'CLARIFICATION',
    priority                TEXT NOT NULL DEFAULT 'MEDIUM',
    related_transaction_id  TEXT REFERENCES transactions(transaction_id) ON DELETE SET NULL,
    source_document_id      TEXT REFERENCES documents(document_id) ON DELETE SET NULL,
    source_ref              TEXT NOT NULL DEFAULT '',
    kb_citations_json       TEXT NOT NULL DEFAULT '[]',
    resolution_status       TEXT NOT NULL DEFAULT 'OPEN',
    -- OPEN | ASKED | ANSWERED | DISMISSED
    created_at              TEXT NOT NULL
);

-- 14. Officer Responses
CREATE TABLE IF NOT EXISTS officer_responses (
    response_id             TEXT PRIMARY KEY,
    question_id             TEXT NOT NULL REFERENCES officer_questions(question_id) ON DELETE CASCADE,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    response_text           TEXT NOT NULL,
    responded_by            TEXT NOT NULL DEFAULT 'Bank Officer',
    created_at              TEXT NOT NULL
);

-- 15. Knowledge Documents
CREATE TABLE IF NOT EXISTS knowledge_documents (
    doc_code                TEXT PRIMARY KEY,
    title                   TEXT NOT NULL,
    description             TEXT NOT NULL DEFAULT '',
    is_simulated            INTEGER NOT NULL DEFAULT 1,
    created_at              TEXT NOT NULL
);

-- 16. Knowledge Versions
CREATE TABLE IF NOT EXISTS knowledge_versions (
    kb_doc_id               TEXT PRIMARY KEY,
    doc_code                TEXT NOT NULL REFERENCES knowledge_documents(doc_code) ON DELETE CASCADE,
    version                 TEXT NOT NULL,
    status                  TEXT NOT NULL CHECK (status IN ('ACTIVE', 'SUPERSEDED')),
    effective_date          TEXT NOT NULL,
    superseded_by           TEXT,
    file_path               TEXT NOT NULL DEFAULT '',
    full_content            TEXT NOT NULL DEFAULT '',
    created_at              TEXT NOT NULL
);

-- 17. Knowledge Chunks
CREATE TABLE IF NOT EXISTS knowledge_chunks (
    chunk_id                TEXT PRIMARY KEY,
    kb_doc_id               TEXT NOT NULL REFERENCES knowledge_versions(kb_doc_id) ON DELETE CASCADE,
    doc_code                TEXT NOT NULL,
    version                 TEXT NOT NULL,
    rule_id                 TEXT NOT NULL,
    heading                 TEXT NOT NULL,
    content                 TEXT NOT NULL,
    embedding_json          TEXT NOT NULL DEFAULT '{}',
    status                  TEXT NOT NULL CHECK (status IN ('ACTIVE', 'SUPERSEDED'))
);

-- 18. Agent Runs
CREATE TABLE IF NOT EXISTS agent_runs (
    run_id                  TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    agent_name              TEXT NOT NULL,
    -- COORDINATOR | AGENT_A_EXTRACTION | AGENT_B_CLASSIFICATION | AGENT_C_CASHFLOW | AGENT_D_STORY_QUERY
    current_task            TEXT NOT NULL,
    status                  TEXT NOT NULL,
    -- PENDING | RUNNING | COMPLETED | NEEDS_REVIEW | FAILED
    input_count             INTEGER NOT NULL DEFAULT 0,
    output_count            INTEGER NOT NULL DEFAULT 0,
    dependencies_json       TEXT NOT NULL DEFAULT '[]',
    review_required         INTEGER NOT NULL DEFAULT 0,
    summary_message         TEXT NOT NULL DEFAULT '',
    execution_ms            INTEGER NOT NULL DEFAULT 0,
    error_message           TEXT,
    started_at              TEXT NOT NULL,
    completed_at            TEXT
);

-- 19. Workflow Events
CREATE TABLE IF NOT EXISTS workflow_events (
    event_id                TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    run_id                  TEXT REFERENCES agent_runs(run_id) ON DELETE SET NULL,
    stage                   TEXT NOT NULL,
    event_status            TEXT NOT NULL,
    message                 TEXT NOT NULL,
    metadata_json           TEXT NOT NULL DEFAULT '{}',
    created_at              TEXT NOT NULL
);

-- 20. Scenarios (Always labelled UNVERIFIED)
CREATE TABLE IF NOT EXISTS scenarios (
    scenario_id             TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    name                    TEXT NOT NULL,
    description             TEXT NOT NULL DEFAULT '',
    label_banner            TEXT NOT NULL DEFAULT 'UNVERIFIED SCENARIO – NOT A CONFIRMED FINANCIAL FACT',
    period_start            TEXT,
    period_end              TEXT,
    included_txn_ids_json   TEXT NOT NULL DEFAULT '[]',
    excluded_txn_ids_json   TEXT NOT NULL DEFAULT '[]',
    baseline_snapshot_json  TEXT NOT NULL DEFAULT '{}',
    scenario_snapshot_json  TEXT NOT NULL DEFAULT '{}',
    delta_snapshot_json     TEXT NOT NULL DEFAULT '{}',
    created_by              TEXT NOT NULL DEFAULT 'Bank Officer',
    created_at              TEXT NOT NULL
);

-- 21. Audit Logs (Never stores private chain-of-thought)
CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id                TEXT PRIMARY KEY,
    borrower_id             TEXT,
    event_type              TEXT NOT NULL,
    actor                   TEXT NOT NULL,
    action_summary          TEXT NOT NULL,
    source_ref              TEXT NOT NULL DEFAULT '',
    details_json            TEXT NOT NULL DEFAULT '{}',
    created_at              TEXT NOT NULL
);

-- 22. Generated Reports
CREATE TABLE IF NOT EXISTS generated_reports (
    report_id               TEXT PRIMARY KEY,
    borrower_id             TEXT NOT NULL REFERENCES borrowers(borrower_id) ON DELETE CASCADE,
    format                  TEXT NOT NULL CHECK (format IN ('pdf', 'xlsx', 'csv')),
    file_name               TEXT NOT NULL,
    file_path               TEXT NOT NULL,
    generated_by            TEXT NOT NULL DEFAULT 'Bank Officer',
    officer_review_status   TEXT NOT NULL DEFAULT 'PENDING_REVIEW',
    summary_json            TEXT NOT NULL DEFAULT '{}',
    generated_at            TEXT NOT NULL
);

-- 23. Evaluation Runs (24-case harness)
CREATE TABLE IF NOT EXISTS eval_runs (
    eval_run_id             TEXT PRIMARY KEY,
    total_cases             INTEGER NOT NULL,
    passed_cases            INTEGER NOT NULL,
    accuracy_pct            REAL NOT NULL,
    metrics_json            TEXT NOT NULL,
    results_json            TEXT NOT NULL,
    created_at              TEXT NOT NULL
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_docs_borrower ON documents(borrower_id);
CREATE INDEX IF NOT EXISTS idx_txns_borrower ON transactions(borrower_id);
CREATE INDEX IF NOT EXISTS idx_txns_borrower_month ON transactions(borrower_id, month_key);
CREATE INDEX IF NOT EXISTS idx_txns_borrower_cat ON transactions(borrower_id, category);
CREATE INDEX IF NOT EXISTS idx_txns_ref ON transactions(borrower_id, reference_id);
CREATE INDEX IF NOT EXISTS idx_dups_borrower ON duplicate_matches(borrower_id);
CREATE INDEX IF NOT EXISTS idx_gaps_borrower ON evidence_gaps(borrower_id);
CREATE INDEX IF NOT EXISTS idx_questions_borrower ON officer_questions(borrower_id);
CREATE INDEX IF NOT EXISTS idx_audit_borrower ON audit_logs(borrower_id, created_at);
CREATE INDEX IF NOT EXISTS idx_agent_runs_borrower ON agent_runs(borrower_id, started_at);
CREATE INDEX IF NOT EXISTS idx_kb_chunks_status ON knowledge_chunks(status, doc_code);
"""


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA_SQL)


def log_audit(
    conn: sqlite3.Connection,
    borrower_id: str | None,
    event_type: str,
    actor: str,
    action_summary: str,
    source_ref: str = "",
    details: dict[str, Any] | None = None,
) -> str:
    audit_id = new_id("AUD")
    conn.execute(
        """
        INSERT INTO audit_logs (
            audit_id, borrower_id, event_type, actor, action_summary,
            source_ref, details_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            audit_id,
            borrower_id,
            event_type,
            actor,
            action_summary,
            source_ref,
            dumps(details or {}),
            utc_now(),
        ),
    )
    return audit_id
