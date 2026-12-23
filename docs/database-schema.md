# Ruralfin AI — Database Schema & Architecture Reference

- **Engine:** Local SQLite (`backend/ruralfin.db`) with PostgreSQL-compatible normalized DDL (`PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`).
- **Tables:** 26 normalized tables across 6 domains.
- **Monetary Precision:** Exact 2-decimal strings (`amount_decimal TEXT`) processed exclusively via Python `Decimal` (`ROUND_HALF_UP`) — never IEEE-754 floats.

## Entity-Relationship Overview

```mermaid
erDiagram
    AUTHORIZED_MEMBERS ||--o{ AUTH_SESSIONS : issues
    BORROWERS ||--o{ DOCUMENTS : owns
    BORROWERS ||--o{ TRANSACTIONS : owns
    BORROWERS ||--o{ DUPLICATE_MATCHES : checks
    BORROWERS ||--o{ TRANSFER_MATCHES : checks
    BORROWERS ||--o{ MONTHLY_CASHFLOW : aggregates
    BORROWERS ||--o{ SEASONAL_PATTERNS : detects
    BORROWERS ||--|| BUSINESS_PROFILES : summarizes
    BORROWERS ||--o{ EVIDENCE_GAPS : flags
    BORROWERS ||--o{ OFFICER_QUESTIONS : asks
    BORROWERS ||--o{ SCENARIOS : simulates
    BORROWERS ||--o{ AGENT_RUNS : executes
    BORROWERS ||--o{ CHAT_MESSAGES : scopes
    BORROWERS ||--o{ GENERATED_REPORTS : exports

    DOCUMENTS ||--o{ DOCUMENT_PAGES : splits
    DOCUMENTS ||--o{ EXTRACTED_TEXT : captures
    DOCUMENTS ||--o{ TRANSACTIONS : extracts

    TRANSACTIONS ||--o{ TRANSACTION_CATEGORIES : audits
    OFFICER_QUESTIONS ||--o{ OFFICER_RESPONSES : records

    KNOWLEDGE_DOCUMENTS ||--o{ KNOWLEDGE_VERSIONS : versions
    KNOWLEDGE_VERSIONS ||--o{ KNOWLEDGE_CHUNKS : chunks
```

## Table Groups (26 Tables)

1. **Authentication & Access Control (2):** `authorized_members` (8 fixed `BNK_EMP_*` accounts, salted PBKDF2-SHA256 hashes, 5-attempt lockout), `auth_sessions` (SHA-256 hashed Bearer tokens, 24h TTL, revocation).
2. **Intake & OCR Provenance (3):** `documents`, `document_pages`, `extracted_text` (preserves original Telugu/English/Romanised text verbatim alongside manual corrections).
3. **Ledger & Reconciliation (4):** `transactions` (8-category `CHECK` constraint, `is_excluded_from_totals` flag), `transaction_categories` (AI + Officer override history), `duplicate_matches` (`EXACT_DUPLICATE` / `PROBABLE_DUPLICATE` / `UNCONFIRMED_REVIEW_REQUIRED`), `transfer_matches`.
4. **Financial Analytics & Officer Review (6):** `monthly_cashflow`, `seasonal_patterns`, `business_profiles`, `evidence_gaps`, `officer_questions`, `officer_responses`.
5. **Multi-Agent, Cited RAG & Scenarios (7):** `knowledge_documents`, `knowledge_versions` (`ACTIVE` vs `SUPERSEDED`), `knowledge_chunks`, `agent_runs`, `workflow_events`, `scenarios` (`UNVERIFIED` snapshots), `chat_messages` (borrower-isolated).
6. **Governance, Audit & Evaluation (4):** `borrowers`, `audit_logs` (zero private chain-of-thought), `generated_reports` (PDF/XLSX/CSV), `eval_runs` (24-case harness).
