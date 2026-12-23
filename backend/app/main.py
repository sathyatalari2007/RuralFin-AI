"""RuralFin AI — FastAPI Backend Application.

Every endpoint enforces borrower-level data isolation, deterministic Decimal financial
calculations, version-aware RAG citations, identifier masking, and strict prohibitions
against credit scoring or lending verdicts.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.auth import (
    authenticate_member,
    ensure_auth_tables,
    list_roster_safe,
    require_member,
    revoke_session,
    seed_authorized_members,
)
from app.agents.chatbot import (
    clear_chat_messages,
    ensure_chat_table,
    handle_chatbot_turn,
    list_chat_messages,
)
from app.agents.coordinator import (
    extract_document_to_db,
    refresh_cashflow_and_analytics,
    run_coordinator_pipeline,
)
from app.agents.llm_client import generate_grounded_text, get_llm_status
from app.config import (
    ALLOWED_UPLOAD_EXTENSIONS,
    APP_NAME,
    BASE_DIR,
    CATEGORIES,
    CORS_ORIGINS,
    DOCUMENT_TYPES,
    MAX_UPLOAD_SIZE_BYTES,
    MAX_UPLOAD_SIZE_MB,
    REPORT_DISCLAIMER,
    REPORTS_DIR,
    SAFETY_BANNER,
    SCENARIO_BANNER,
    UPLOADS_DIR,
)
from app.db.database import (
    get_conn,
    init_db,
    loads,
    dumps,
    log_audit,
    new_id,
    row_to_dict,
    rows_to_dicts,
    utc_now,
)
from app.db.seed import seed_database
from app.eval_harness import run_24_case_evaluation
from app.guardrails.masker import mask_identifier, mask_text
from app.guardrails.policy_gate import check_credit_decision_guardrail
from app.rag.kb_engine import parse_markdown_kb, retrieve_rules, upsert_kb_document
from app.reports.generator import (
    generate_csv_report,
    generate_excel_report,
    generate_pdf_report,
)
from app.tools.arithmetic import compute_cashflow, compute_scenario_delta, compute_seasonality, fmt_dec, to_dec
from app.tools.doc_parser import find_tesseract_binary
from app.tools.multilingual_norm import normalise_description

app = FastAPI(
    title=f"{APP_NAME} API",
    description="Rural Borrower Financial Intelligence and Evidence Review Assistant (Simulated Fictional Data Only)",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db()
    with get_conn() as conn:
        ensure_auth_tables(conn)
        seed_authorized_members(conn)
        ensure_chat_table(conn)
        seed_database(conn, force=False)
        existing_eval = conn.execute("SELECT COUNT(*) AS c FROM eval_runs").fetchone()["c"]
        if existing_eval == 0:
            run_24_case_evaluation(conn)


# Protected router: EVERY data endpoint requires a valid Bearer session token
protected_api = APIRouter(dependencies=[Depends(require_member)])


class LoginRequest(BaseModel):
    member_id: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=1, max_length=128)


@app.post("/api/auth/login")
def login(payload: LoginRequest) -> dict[str, Any]:
    with get_conn() as conn:
        return authenticate_member(conn, payload.member_id, payload.password)


@protected_api.get("/api/auth/me")
def get_current_member(member: dict[str, Any] = Depends(require_member)) -> dict[str, Any]:
    return member


@protected_api.post("/api/auth/logout")
def logout(
    authorization: str | None = Header(default=None),
    member: dict[str, Any] = Depends(require_member),
) -> dict[str, Any]:
    token = authorization[7:].strip() if (authorization and authorization.lower().startswith("bearer ")) else None
    with get_conn() as conn:
        revoke_session(conn, token, member["member_id"])
    return {"status": "signed_out"}


@protected_api.get("/api/auth/members")
def list_authorized_members() -> list[dict[str, Any]]:
    with get_conn() as conn:
        return list_roster_safe(conn)


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------
class BorrowerCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    contact_identifier: str = Field(default="XXXXXX0000", max_length=40)
    village: str = Field(default="", max_length=120)
    district: str = Field(default="", max_length=120)
    state: str = Field(default="Andhra Pradesh", max_length=80)
    occupation: str = Field(..., min_length=2, max_length=120)
    activity_type: str = Field(..., min_length=2, max_length=120)
    agriculture_activity: str = ""
    dairy_activity: str = ""
    operating_period: str = ""
    declared_activities: list[str] = Field(default_factory=list)
    record_period_start: str = ""
    record_period_end: str = ""
    declared_monthly_inflow: str | None = None
    officer_remarks: str = ""


class BorrowerUpdate(BaseModel):
    name: str | None = None
    contact_identifier: str | None = None
    village: str | None = None
    district: str | None = None
    state: str | None = None
    occupation: str | None = None
    activity_type: str | None = None
    agriculture_activity: str | None = None
    dairy_activity: str | None = None
    operating_period: str | None = None
    declared_activities: list[str] | None = None
    record_period_start: str | None = None
    record_period_end: str | None = None
    declared_monthly_inflow: str | None = None
    officer_remarks: str | None = None
    is_archived: int | None = None


class ConfirmProfileRequest(BaseModel):
    officer_name: str = Field(default="Bank Officer", min_length=2)
    acknowledge_open_items: bool = True
    remarks: str = ""


class DocumentCategoryUpdate(BaseModel):
    document_category: str
    officer_name: str = "Bank Officer"


class ExtractedTextCorrection(BaseModel):
    corrected_text: str
    normalised_english: str | None = None
    officer_name: str = "Bank Officer"


class TransactionOverride(BaseModel):
    category: str
    explanation: str = ""
    override_reason: str = Field(..., min_length=3)
    corrected_description: str | None = None
    officer_name: str = "Bank Officer"
    review_status: str = "OVERRIDDEN"


class DuplicateDecision(BaseModel):
    officer_decision: str  # CONFIRMED_DUPLICATE | SEPARATE_TRANSACTIONS | KEEP_FOR_REVIEW | REJECTED_MATCH
    decision_note: str = ""
    decided_by: str = "Bank Officer"


class TransferDecision(BaseModel):
    officer_decision: str  # CONFIRMED_TRANSFER | NOT_TRANSFER | KEEP_FOR_REVIEW
    decision_note: str = ""
    decided_by: str = "Bank Officer"


class GapResolution(BaseModel):
    review_status: str  # OPEN | REVIEWED | CLARIFICATION_REQUESTED | RESOLVED | KEPT_UNRESOLVED
    officer_remarks: str = ""
    resolved_by: str = "Bank Officer"


class QuestionResponseBody(BaseModel):
    response_text: str = Field(..., min_length=2)
    responded_by: str = "Bank Officer"
    resolution_status: str = "ANSWERED"


class ScenarioCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: str = ""
    period_start: str | None = None
    period_end: str | None = None
    included_txn_ids: list[str] = Field(default_factory=list)
    excluded_txn_ids: list[str] = Field(default_factory=list)
    created_by: str = "Bank Officer"


class OfficerAskRequest(BaseModel):
    question: str = Field(..., min_length=2)
    borrower_id: str | None = None


class KBCreateRequest(BaseModel):
    doc_code: str = Field(..., min_length=3, max_length=30)
    title: str = Field(..., min_length=3, max_length=150)
    version: str = Field(default="v1", max_length=16)
    status: str = Field(default="ACTIVE")
    content: str = Field(..., min_length=20)
    supersede_previous: bool = False


class KBSearchRequest(BaseModel):
    query: str = Field(..., min_length=2)
    top_k: int = 5
    include_superseded: bool = False


# ---------------------------------------------------------------------------
# Helper: Borrower Case Bundle
# ---------------------------------------------------------------------------
def _get_borrower_or_404(conn: Any, borrower_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM borrowers WHERE borrower_id = ?", (borrower_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Borrower '{borrower_id}' not found.")
    d = dict(row)
    d["declared_activities"] = loads(d.get("declared_activities"), [])
    d["contact_identifier"] = mask_identifier(d.get("contact_identifier"))
    return d


def _build_borrower_bundle(conn: Any, borrower_id: str) -> dict[str, Any]:
    borrower = _get_borrower_or_404(conn, borrower_id)
    docs = rows_to_dicts(conn.execute("SELECT * FROM documents WHERE borrower_id = ? ORDER BY uploaded_at DESC", (borrower_id,)).fetchall())
    for d in docs:
        d["source_metadata"] = loads(d.get("source_metadata_json"), {})
    txns = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE borrower_id = ? ORDER BY COALESCE(txn_date, '9999-99-99'), transaction_id", (borrower_id,)).fetchall())
    for t in txns:
        t["validation_warnings"] = loads(t.get("validation_warnings"), [])
        t["citations"] = loads(t.get("citation_refs_json"), [])
        t["masked_account_ref"] = mask_text(t.get("masked_account_ref"))
    dups = rows_to_dicts(conn.execute("SELECT * FROM duplicate_matches WHERE borrower_id = ? ORDER BY similarity_score DESC", (borrower_id,)).fetchall())
    for dm in dups:
        dm["evidence"] = loads(dm.get("evidence_json"), {})
    transfers = rows_to_dicts(conn.execute("SELECT * FROM transfer_matches WHERE borrower_id = ?", (borrower_id,)).fetchall())
    gaps = rows_to_dicts(conn.execute("SELECT * FROM evidence_gaps WHERE borrower_id = ? ORDER BY CASE severity WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 ELSE 3 END, identified_at DESC", (borrower_id,)).fetchall())
    questions = rows_to_dicts(conn.execute("SELECT * FROM officer_questions WHERE borrower_id = ? ORDER BY CASE priority WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 ELSE 3 END, created_at DESC", (borrower_id,)).fetchall())
    for q in questions:
        q["citations"] = loads(q.get("kb_citations_json"), [])
        q["responses"] = rows_to_dicts(conn.execute("SELECT * FROM officer_responses WHERE question_id = ? ORDER BY created_at DESC", (q["question_id"],)).fetchall())
    patterns = rows_to_dicts(conn.execute("SELECT * FROM seasonal_patterns WHERE borrower_id = ?", (borrower_id,)).fetchall())
    for p in patterns:
        p["months"] = loads(p.get("months_json"), [])
        p["transaction_ids"] = loads(p.get("transaction_ids_json"), [])
    bp_row = row_to_dict(conn.execute("SELECT * FROM business_profiles WHERE borrower_id = ?", (borrower_id,)).fetchone())
    if bp_row:
        for k in ("major_receipt_sources", "recurring_expenses", "customer_references", "supplier_references", "asset_evidence"):
            bp_row[k] = loads(bp_row.get(k), [])
        bp_row["document_coverage"] = loads(bp_row.get("document_coverage_json"), {})
        bp_row["activity_comparison"] = loads(bp_row.get("activity_comparison_json"), [])
    cf = compute_cashflow(txns, period_start=borrower.get("record_period_start") or None, period_end=borrower.get("record_period_end") or None)
    audits = rows_to_dicts(conn.execute("SELECT * FROM audit_logs WHERE borrower_id = ? ORDER BY created_at DESC LIMIT 100", (borrower_id,)).fetchall())
    for a in audits:
        a["details"] = loads(a.get("details_json"), {})
    return {
        "borrower": borrower,
        "documents": docs,
        "transactions": txns,
        "duplicate_matches": dups,
        "transfer_matches": transfers,
        "evidence_gaps": gaps,
        "officer_questions": questions,
        "seasonal_patterns": patterns,
        "business_profile": bp_row,
        "cashflow": cf,
        "audit_logs": audits,
    }


# ---------------------------------------------------------------------------
# Health & Overview Dashboard
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health() -> dict[str, Any]:
    with get_conn() as conn:
        active_kb = conn.execute("SELECT COUNT(*) AS c FROM knowledge_versions WHERE status = 'ACTIVE'").fetchone()["c"]
        superseded_kb = conn.execute("SELECT COUNT(*) AS c FROM knowledge_versions WHERE status = 'SUPERSEDED'").fetchone()["c"]
        borrowers = conn.execute("SELECT COUNT(*) AS c FROM borrowers WHERE is_archived = 0").fetchone()["c"]
    return {
        "status": "ok",
        "app": APP_NAME,
        "safety_banner": SAFETY_BANNER,
        "llm": get_llm_status(),
        "kb_active_versions": active_kb,
        "kb_superseded_versions": superseded_kb,
        "active_borrowers": borrowers,
        "categories": CATEGORIES,
        "document_types": DOCUMENT_TYPES,
    }


@protected_api.get("/api/overview")
def overview_dashboard(borrower_id: str | None = None) -> dict[str, Any]:
    with get_conn() as conn:
        b_filter = "AND borrower_id = ?" if borrower_id else ""
        b_args = (borrower_id,) if borrower_id else ()

        total_borrowers = conn.execute("SELECT COUNT(*) AS c FROM borrowers WHERE is_archived = 0").fetchone()["c"]
        total_docs = conn.execute(f"SELECT COUNT(*) AS c FROM documents WHERE 1=1 {b_filter}", b_args).fetchone()["c"]
        total_txns = conn.execute(f"SELECT COUNT(*) AS c FROM transactions WHERE 1=1 {b_filter}", b_args).fetchone()["c"]
        awaiting_cls = conn.execute(f"SELECT COUNT(*) AS c FROM transactions WHERE review_status = 'PENDING_REVIEW' {b_filter}", b_args).fetchone()["c"]
        confirmed_dups = conn.execute(f"SELECT COUNT(*) AS c FROM duplicate_matches WHERE officer_decision = 'CONFIRMED_DUPLICATE' {b_filter}", b_args).fetchone()["c"]
        probable_dups = conn.execute(f"SELECT COUNT(*) AS c FROM duplicate_matches WHERE officer_decision = 'PENDING' {b_filter}", b_args).fetchone()["c"]
        unresolved_gaps = conn.execute(f"SELECT COUNT(*) AS c FROM evidence_gaps WHERE review_status = 'OPEN' {b_filter}", b_args).fetchone()["c"]
        completed_profiles = conn.execute("SELECT COUNT(*) AS c FROM borrowers WHERE case_status = 'CONFIRMED' AND is_archived = 0").fetchone()["c"]

        txns = rows_to_dicts(conn.execute(f"SELECT * FROM transactions WHERE 1=1 {b_filter}", b_args).fetchall())
        cf = compute_cashflow(txns)

        activity_dist = rows_to_dicts(
            conn.execute("SELECT activity_type AS name, COUNT(*) AS value FROM borrowers WHERE is_archived = 0 GROUP BY activity_type ORDER BY value DESC").fetchall()
        )
        doc_status_dist = rows_to_dicts(
            conn.execute(f"SELECT processing_status AS name, COUNT(*) AS value FROM documents WHERE 1=1 {b_filter} GROUP BY processing_status", b_args).fetchall()
        )
        gap_type_dist = rows_to_dicts(
            conn.execute(f"SELECT gap_type AS name, COUNT(*) AS value FROM evidence_gaps WHERE review_status = 'OPEN' {b_filter} GROUP BY gap_type ORDER BY value DESC LIMIT 8", b_args).fetchall()
        )
        recent_borrowers = rows_to_dicts(
            conn.execute("SELECT borrower_id, name, occupation, activity_type, case_status, updated_at FROM borrowers WHERE is_archived = 0 ORDER BY borrower_id LIMIT 8").fetchall()
        )
        recent_docs = rows_to_dicts(
            conn.execute(f"SELECT document_id, borrower_id, original_filename, document_category, processing_status, ocr_confidence, uploaded_at FROM documents WHERE 1=1 {b_filter} ORDER BY uploaded_at DESC LIMIT 8", b_args).fetchall()
        )
        recent_runs = rows_to_dicts(
            conn.execute(f"SELECT run_id, borrower_id, agent_name, status, summary_message, execution_ms, started_at FROM agent_runs WHERE 1=1 {b_filter} ORDER BY started_at DESC LIMIT 10", b_args).fetchall()
        )
        critical_alerts = rows_to_dicts(
            conn.execute(f"SELECT gap_id, borrower_id, gap_type, severity, description FROM evidence_gaps WHERE review_status = 'OPEN' AND severity = 'HIGH' {b_filter} ORDER BY identified_at DESC LIMIT 8", b_args).fetchall()
        )

    return {
        "kpis": {
            "total_borrowers": total_borrowers,
            "total_documents": total_docs,
            "total_transactions": total_txns,
            "awaiting_classification": awaiting_cls,
            "confirmed_duplicates": confirmed_dups,
            "probable_duplicate_candidates": probable_dups,
            "unresolved_evidence_gaps": unresolved_gaps,
            "completed_profiles": completed_profiles,
        },
        "cashflow_totals": cf["totals"],
        "monthly_movement": cf["monthly"],
        "category_distribution": cf["category_breakdown"],
        "activity_distribution": activity_dist,
        "document_status_distribution": doc_status_dist,
        "evidence_gap_trends": gap_type_dist,
        "recent_borrowers": recent_borrowers,
        "recent_documents": recent_docs,
        "recent_agent_runs": recent_runs,
        "critical_alerts": critical_alerts,
        "safety_banner": SAFETY_BANNER,
    }


# ---------------------------------------------------------------------------
# Borrowers (Selection Portal & CRUD)
# ---------------------------------------------------------------------------
@protected_api.get("/api/borrowers")
def list_borrowers(
    search: str | None = None,
    occupation: str | None = None,
    activity_type: str | None = None,
    status: str | None = None,
    include_archived: bool = False,
) -> list[dict[str, Any]]:
    with get_conn() as conn:
        clauses = ["1=1"]
        args: list[Any] = []
        if not include_archived:
            clauses.append("is_archived = 0")
        if search:
            clauses.append("(borrower_id LIKE ? OR name LIKE ? OR village LIKE ?)")
            s = f"%{search}%"
            args.extend([s, s, s])
        if occupation:
            clauses.append("occupation LIKE ?")
            args.append(f"%{occupation}%")
        if activity_type:
            clauses.append("activity_type = ?")
            args.append(activity_type)
        if status:
            clauses.append("case_status = ?")
            args.append(status)

        rows = rows_to_dicts(
            conn.execute(f"SELECT * FROM borrowers WHERE {' AND '.join(clauses)} ORDER BY borrower_id", tuple(args)).fetchall()
        )
        out: list[dict[str, Any]] = []
        for b in rows:
            bid = b["borrower_id"]
            b["declared_activities"] = loads(b.get("declared_activities"), [])
            b["contact_identifier"] = mask_identifier(b.get("contact_identifier"))
            b["document_count"] = conn.execute("SELECT COUNT(*) AS c FROM documents WHERE borrower_id = ?", (bid,)).fetchone()["c"]
            b["transaction_count"] = conn.execute("SELECT COUNT(*) AS c FROM transactions WHERE borrower_id = ?", (bid,)).fetchone()["c"]
            b["missing_evidence_count"] = conn.execute("SELECT COUNT(*) AS c FROM evidence_gaps WHERE borrower_id = ? AND review_status = 'OPEN'", (bid,)).fetchone()["c"]
            b["duplicate_review_count"] = conn.execute("SELECT COUNT(*) AS c FROM duplicate_matches WHERE borrower_id = ? AND officer_decision = 'PENDING'", (bid,)).fetchone()["c"]
            out.append(b)
        return out


@protected_api.post("/api/borrowers")
def create_borrower(payload: BorrowerCreate) -> dict[str, Any]:
    with get_conn() as conn:
        # Sequential readable ID: BR-011, BR-012, ...
        rows = conn.execute("SELECT borrower_id FROM borrowers").fetchall()
        nums = []
        for r in rows:
            if r["borrower_id"].startswith("BR-"):
                try:
                    nums.append(int(r["borrower_id"].split("-")[1]))
                except ValueError:
                    pass
        next_num = max(nums, default=0) + 1
        bid = f"BR-{next_num:03d}"
        now = utc_now()
        conn.execute(
            """
            INSERT INTO borrowers (
                borrower_id, name, contact_identifier, village, district, state,
                occupation, activity_type, agriculture_activity, dairy_activity,
                operating_period, declared_activities, record_period_start, record_period_end,
                declared_monthly_inflow, officer_remarks, case_status,
                last_processing_status, is_synthetic, is_archived, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'NEW', 'PENDING', 1, 0, ?, ?)
            """,
            (
                bid, payload.name.strip(), mask_identifier(payload.contact_identifier),
                payload.village, payload.district, payload.state,
                payload.occupation, payload.activity_type,
                payload.agriculture_activity, payload.dairy_activity,
                payload.operating_period, dumps(payload.declared_activities),
                payload.record_period_start, payload.record_period_end,
                payload.declared_monthly_inflow, payload.officer_remarks, now, now,
            ),
        )
        log_audit(conn, bid, "BORROWER_CREATED", "OFFICER", f"Registered fictional borrower {bid} ({payload.name}).", source_ref=bid)
        return _get_borrower_or_404(conn, bid)


@protected_api.get("/api/borrowers/{borrower_id}")
def get_borrower_detail(borrower_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        return _build_borrower_bundle(conn, borrower_id)


@protected_api.patch("/api/borrowers/{borrower_id}")
def update_borrower(borrower_id: str, payload: BorrowerUpdate) -> dict[str, Any]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        data = payload.model_dump(exclude_unset=True)
        if "declared_activities" in data:
            data["declared_activities"] = dumps(data["declared_activities"])
        if "contact_identifier" in data and data["contact_identifier"] is not None:
            data["contact_identifier"] = mask_identifier(data["contact_identifier"])
        if data:
            data["updated_at"] = utc_now()
            sets = ", ".join(f"{k} = ?" for k in data.keys())
            conn.execute(f"UPDATE borrowers SET {sets} WHERE borrower_id = ?", (*data.values(), borrower_id))
            log_audit(conn, borrower_id, "BORROWER_UPDATED", "OFFICER", f"Updated borrower profile fields: {', '.join(data.keys())}", source_ref=borrower_id)
        return _get_borrower_or_404(conn, borrower_id)


@protected_api.post("/api/borrowers/{borrower_id}/confirm")
def confirm_borrower_profile(borrower_id: str, payload: ConfirmProfileRequest) -> dict[str, Any]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        if not payload.acknowledge_open_items:
            raise HTTPException(status_code=400, detail="Officer must acknowledge open evidence items before confirming profile.")
        now = utc_now()
        conn.execute(
            "UPDATE borrowers SET case_status = 'CONFIRMED', confirmed_by = ?, confirmed_at = ?, updated_at = ? WHERE borrower_id = ?",
            (payload.officer_name, now, now, borrower_id),
        )
        log_audit(
            conn, borrower_id, "PROFILE_CONFIRMED", payload.officer_name,
            f"Officer confirmed evidence profile for {borrower_id}. Remarks: {payload.remarks or 'None'}. (No lending verdict made.)",
            source_ref=borrower_id,
        )
        return _get_borrower_or_404(conn, borrower_id)


# ---------------------------------------------------------------------------
# Multi-Format Document Upload & OCR Centre
# ---------------------------------------------------------------------------
@protected_api.get("/api/borrowers/{borrower_id}/documents")
def list_documents(borrower_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        docs = rows_to_dicts(conn.execute("SELECT * FROM documents WHERE borrower_id = ? ORDER BY uploaded_at DESC", (borrower_id,)).fetchall())
        for d in docs:
            d["source_metadata"] = loads(d.get("source_metadata_json"), {})
            d["extracted_txn_count"] = conn.execute("SELECT COUNT(*) AS c FROM transactions WHERE document_id = ?", (d["document_id"],)).fetchone()["c"]
        return docs


@protected_api.post("/api/borrowers/{borrower_id}/documents")
async def upload_documents(
    borrower_id: str,
    files: list[UploadFile] = File(...),
    document_category: str = Form("unknown_document"),
    auto_process: bool = Form(True),
) -> dict[str, Any]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        results: list[dict[str, Any]] = []
        dest_dir = UPLOADS_DIR / borrower_id
        dest_dir.mkdir(parents=True, exist_ok=True)

        for f in files:
            fname = Path(f.filename or "upload.txt").name
            ext = Path(fname).suffix.lower()
            if ext not in ALLOWED_UPLOAD_EXTENSIONS:
                results.append({"filename": fname, "status": "FAILED", "error": f"Unsupported file format '{ext}'."})
                continue
            content = await f.read()
            if len(content) > MAX_UPLOAD_SIZE_BYTES:
                results.append({"filename": fname, "status": "FAILED", "error": f"File exceeds {MAX_UPLOAD_SIZE_MB} MB limit."})
                continue

            doc_id = new_id("DOC")
            safe_name = f"{doc_id}_{fname}"
            dest = dest_dir / safe_name
            dest.write_bytes(content)

            conn.execute(
                """
                INSERT INTO documents (
                    document_id, borrower_id, original_filename, stored_path, file_ext,
                    mime_type, file_size_bytes, document_category, officer_category_override,
                    processing_status, source_metadata_json, uploaded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'UPLOADED', ?, ?)
                """,
                (
                    doc_id, borrower_id, fname, str(dest), ext,
                    f.content_type or "application/octet-stream", len(content),
                    document_category,
                    document_category if document_category != "unknown_document" else None,
                    dumps({"synthetic": True, "original_size": len(content)}),
                    utc_now(),
                ),
            )
            log_audit(conn, borrower_id, "DOCUMENT_UPLOADED", "OFFICER", f"Uploaded '{fname}' ({len(content)} bytes) for {borrower_id}.", source_ref=doc_id)
            item: dict[str, Any] = {"document_id": doc_id, "filename": fname, "status": "UPLOADED"}
            if auto_process:
                ext_res = extract_document_to_db(conn, doc_id)
                item.update(ext_res)
            results.append(item)

        if auto_process:
            run_coordinator_pipeline(conn, borrower_id, reprocess_docs=False)

        return {"borrower_id": borrower_id, "uploaded": results}


@protected_api.get("/api/documents/{document_id}")
def get_document_extraction(document_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        doc = row_to_dict(conn.execute("SELECT * FROM documents WHERE document_id = ?", (document_id,)).fetchone())
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        pages = rows_to_dicts(conn.execute("SELECT * FROM document_pages WHERE document_id = ? ORDER BY page_number", (document_id,)).fetchall())
        lines = rows_to_dicts(conn.execute("SELECT * FROM extracted_text WHERE document_id = ? ORDER BY rowid", (document_id,)).fetchall())
        txns = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE document_id = ? ORDER BY COALESCE(txn_date, '9999-99-99')", (document_id,)).fetchall())
        for t in txns:
            t["validation_warnings"] = loads(t.get("validation_warnings"), [])
            t["citations"] = loads(t.get("citation_refs_json"), [])
        return {"document": doc, "pages": pages, "extracted_lines": lines, "transactions": txns}


@protected_api.get("/api/documents/{document_id}/file")
def download_document_file(document_id: str) -> FileResponse:
    with get_conn() as conn:
        doc = row_to_dict(conn.execute("SELECT stored_path, original_filename, mime_type FROM documents WHERE document_id = ?", (document_id,)).fetchone())
    if not doc or not Path(doc["stored_path"]).exists():
        raise HTTPException(status_code=404, detail="Document file not found on disk")
    return FileResponse(doc["stored_path"], filename=doc["original_filename"], media_type=doc["mime_type"])


@protected_api.patch("/api/documents/{document_id}/category")
def update_document_category(document_id: str, payload: DocumentCategoryUpdate) -> dict[str, Any]:
    with get_conn() as conn:
        doc = row_to_dict(conn.execute("SELECT * FROM documents WHERE document_id = ?", (document_id,)).fetchone())
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        conn.execute(
            "UPDATE documents SET document_category = ?, officer_category_override = ? WHERE document_id = ?",
            (payload.document_category, payload.document_category, document_id),
        )
        log_audit(conn, doc["borrower_id"], "DOC_CATEGORY_CHANGED", payload.officer_name, f"Changed document category for {document_id} to {payload.document_category}.", source_ref=document_id)
        return {"document_id": document_id, "document_category": payload.document_category}


@protected_api.post("/api/documents/{document_id}/reprocess")
def reprocess_document(document_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        doc = row_to_dict(conn.execute("SELECT * FROM documents WHERE document_id = ?", (document_id,)).fetchone())
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        res = extract_document_to_db(conn, document_id)
        run_coordinator_pipeline(conn, doc["borrower_id"], reprocess_docs=False)
        return res


@protected_api.post("/api/documents/{document_id}/status")
def set_document_status(document_id: str, status: str = Query(...)) -> dict[str, Any]:
    if status not in {"APPROVED", "NEEDS_REVIEW", "UNREADABLE"}:
        raise HTTPException(status_code=400, detail="Invalid status")
    with get_conn() as conn:
        doc = row_to_dict(conn.execute("SELECT * FROM documents WHERE document_id = ?", (document_id,)).fetchone())
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        conn.execute("UPDATE documents SET processing_status = ? WHERE document_id = ?", (status, document_id))
        log_audit(conn, doc["borrower_id"], "DOC_STATUS_CHANGED", "OFFICER", f"Set document {document_id} status to {status}.", source_ref=document_id)
        return {"document_id": document_id, "processing_status": status}


@protected_api.patch("/api/extracted-text/{text_id}")
def correct_extracted_text(text_id: str, payload: ExtractedTextCorrection) -> dict[str, Any]:
    with get_conn() as conn:
        row = row_to_dict(conn.execute("SELECT * FROM extracted_text WHERE text_id = ?", (text_id,)).fetchone())
        if not row:
            raise HTTPException(status_code=404, detail="Extracted text entry not found")
        norm = normalise_description(payload.corrected_text)
        eng = payload.normalised_english or norm["normalised_english"]
        conn.execute(
            "UPDATE extracted_text SET corrected_text = ?, normalised_english = ?, is_corrected = 1 WHERE text_id = ?",
            (payload.corrected_text, eng, text_id),
        )
        log_audit(conn, row["borrower_id"], "OCR_CORRECTION", payload.officer_name, f"Corrected OCR line {text_id} (original preserved).", source_ref=row["document_id"])
        return {"text_id": text_id, "original_text": row["original_text"], "corrected_text": payload.corrected_text, "normalised_english": eng}


# ---------------------------------------------------------------------------
# Multi-Agent Workflow Execution & Inspection
# ---------------------------------------------------------------------------
@protected_api.post("/api/borrowers/{borrower_id}/analyze")
def trigger_pipeline(borrower_id: str, reprocess_docs: bool = False) -> dict[str, Any]:
    with get_conn() as conn:
        return run_coordinator_pipeline(conn, borrower_id, reprocess_docs=reprocess_docs)


@protected_api.get("/api/borrowers/{borrower_id}/agents")
def get_agent_workflow(borrower_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        runs = rows_to_dicts(conn.execute("SELECT * FROM agent_runs WHERE borrower_id = ? ORDER BY started_at DESC LIMIT 40", (borrower_id,)).fetchall())
        for r in runs:
            r["dependencies"] = loads(r.get("dependencies_json"), [])
        events = rows_to_dicts(conn.execute("SELECT * FROM workflow_events WHERE borrower_id = ? ORDER BY created_at DESC LIMIT 60", (borrower_id,)).fetchall())
        for e in events:
            e["metadata"] = loads(e.get("metadata_json"), {})
        return {"runs": runs, "events": events, "llm": get_llm_status()}


# ---------------------------------------------------------------------------
# Transactions & Multilingual View
# ---------------------------------------------------------------------------
@protected_api.get("/api/borrowers/{borrower_id}/transactions")
def list_transactions(
    borrower_id: str,
    category: str | None = None,
    month_key: str | None = None,
    document_id: str | None = None,
    language: str | None = None,
    review_status: str | None = None,
    search: str | None = None,
) -> list[dict[str, Any]]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        clauses = ["borrower_id = ?"]
        args: list[Any] = [borrower_id]
        if category:
            clauses.append("category = ?")
            args.append(category)
        if month_key:
            clauses.append("month_key = ?")
            args.append(month_key)
        if document_id:
            clauses.append("document_id = ?")
            args.append(document_id)
        if language:
            clauses.append("detected_language = ?")
            args.append(language)
        if review_status:
            clauses.append("review_status = ?")
            args.append(review_status)
        if search:
            clauses.append("(transaction_id LIKE ? OR original_description LIKE ? OR normalised_description LIKE ? OR reference_id LIKE ?)")
            s = f"%{search}%"
            args.extend([s, s, s, s])
        rows = rows_to_dicts(
            conn.execute(f"SELECT * FROM transactions WHERE {' AND '.join(clauses)} ORDER BY COALESCE(txn_date, '9999-99-99'), transaction_id", tuple(args)).fetchall()
        )
        for t in rows:
            t["validation_warnings"] = loads(t.get("validation_warnings"), [])
            t["citations"] = loads(t.get("citation_refs_json"), [])
            t["masked_account_ref"] = mask_text(t.get("masked_account_ref"))
            t["history"] = rows_to_dicts(conn.execute("SELECT * FROM transaction_categories WHERE transaction_id = ? ORDER BY created_at DESC", (t["transaction_id"],)).fetchall())
        return rows


@protected_api.patch("/api/transactions/{transaction_id}/classification")
def override_transaction(transaction_id: str, payload: TransactionOverride) -> dict[str, Any]:
    if payload.category not in CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Category must be one of {CATEGORIES}")
    with get_conn() as conn:
        txn = row_to_dict(conn.execute("SELECT * FROM transactions WHERE transaction_id = ?", (transaction_id,)).fetchone())
        if not txn:
            raise HTTPException(status_code=404, detail="Transaction not found")
        now = utc_now()
        exp = payload.explanation or f"Officer assigned {payload.category}: {payload.override_reason}"
        conn.execute(
            """
            UPDATE transactions
            SET category = ?, classification_explanation = ?, corrected_description = COALESCE(?, corrected_description),
                review_status = ?, classification_confidence = 1.0, updated_at = ?
            WHERE transaction_id = ?
            """,
            (payload.category, exp, payload.corrected_description, payload.review_status, now, transaction_id),
        )
        conn.execute(
            """
            INSERT INTO transaction_categories (
                cat_history_id, transaction_id, borrower_id, category, confidence,
                explanation, kb_citations_json, actor_type, actor_id, override_reason, created_at
            ) VALUES (?, ?, ?, ?, 1.0, ?, '[]', 'OFFICER', ?, ?, ?)
            """,
            (new_id("CH"), transaction_id, txn["borrower_id"], payload.category, exp, payload.officer_name, payload.override_reason, now),
        )
        log_audit(
            conn, txn["borrower_id"], "CLASSIFICATION_OVERRIDE", payload.officer_name,
            f"Changed {transaction_id} from {txn['category']} to {payload.category}. Reason: {payload.override_reason}",
            source_ref=transaction_id,
        )
        refresh_cashflow_and_analytics(conn, txn["borrower_id"])
        return dict(conn.execute("SELECT * FROM transactions WHERE transaction_id = ?", (transaction_id,)).fetchone())


# ---------------------------------------------------------------------------
# Duplicate & Transfer Reconciliation
# ---------------------------------------------------------------------------
@protected_api.get("/api/borrowers/{borrower_id}/reconciliation")
def get_reconciliation(borrower_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        b = _get_borrower_or_404(conn, borrower_id)
        txn_list = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE borrower_id = ?", (borrower_id,)).fetchall())
        txns = {r["transaction_id"]: r for r in txn_list}
        dups = rows_to_dicts(conn.execute("SELECT * FROM duplicate_matches WHERE borrower_id = ? ORDER BY similarity_score DESC", (borrower_id,)).fetchall())
        for dm in dups:
            dm["evidence"] = loads(dm.get("evidence_json"), {})
            dm["primary_txn"] = txns.get(dm["primary_transaction_id"])
            dm["candidate_txn"] = txns.get(dm["candidate_transaction_id"])
        transfers = rows_to_dicts(conn.execute("SELECT * FROM transfer_matches WHERE borrower_id = ?", (borrower_id,)).fetchall())
        for tr in transfers:
            tr["source_txn"] = txns.get(tr["source_transaction_id"])
            tr["counter_txn"] = txns.get(tr["counter_transaction_id"]) if tr.get("counter_transaction_id") else None
        cf = compute_cashflow(txn_list, period_start=b.get("record_period_start") or None, period_end=b.get("record_period_end") or None)
        excluded_amt = sum((to_dec(t.get("amount_decimal")) for t in txn_list if t.get("is_excluded_from_totals")), to_dec(0))
        return {
            "duplicate_matches": dups,
            "transfer_matches": transfers,
            "cashflow_totals": cf["totals"],
            "reconciliation_status": cf["reconciliation"]["status"],
            "excluded_amount": fmt_dec(excluded_amt),
        }


@protected_api.post("/api/duplicates/{match_id}/decide")
def decide_duplicate(match_id: str, payload: DuplicateDecision) -> dict[str, Any]:
    allowed = {"CONFIRMED_DUPLICATE", "SEPARATE_TRANSACTIONS", "KEEP_FOR_REVIEW", "REJECTED_MATCH"}
    if payload.officer_decision not in allowed:
        raise HTTPException(status_code=400, detail=f"Decision must be one of {sorted(allowed)}")
    with get_conn() as conn:
        dm = row_to_dict(conn.execute("SELECT * FROM duplicate_matches WHERE match_id = ?", (match_id,)).fetchone())
        if not dm:
            raise HTTPException(status_code=404, detail="Duplicate match not found")
        now = utc_now()
        conn.execute(
            "UPDATE duplicate_matches SET officer_decision = ?, decision_note = ?, decided_by = ?, decided_at = ? WHERE match_id = ?",
            (payload.officer_decision, payload.decision_note, payload.decided_by, now, match_id),
        )
        # Confirmed duplicates are excluded from totals (counted ONCE via primary); NEVER deleted!
        if payload.officer_decision == "CONFIRMED_DUPLICATE":
            conn.execute(
                "UPDATE transactions SET duplicate_state = 'EXCLUDED_DUPLICATE', is_excluded_from_totals = 1, updated_at = ? WHERE transaction_id = ?",
                (now, dm["candidate_transaction_id"]),
            )
        else:
            conn.execute(
                "UPDATE transactions SET duplicate_state = 'UNIQUE', is_excluded_from_totals = 0, updated_at = ? WHERE transaction_id IN (?, ?)",
                (now, dm["primary_transaction_id"], dm["candidate_transaction_id"]),
            )
        log_audit(
            conn, dm["borrower_id"], "DUPLICATE_DECISION", payload.decided_by,
            f"Marked {dm['primary_transaction_id']} vs {dm['candidate_transaction_id']} as {payload.officer_decision}.",
            source_ref=match_id,
        )
        analytics = refresh_cashflow_and_analytics(conn, dm["borrower_id"])
        return {
            "match_id": match_id,
            "officer_decision": payload.officer_decision,
            "cashflow_totals": analytics["cashflow"]["totals"],
        }


@protected_api.post("/api/transfers/{transfer_id}/decide")
def decide_transfer(transfer_id: str, payload: TransferDecision) -> dict[str, Any]:
    with get_conn() as conn:
        tr = row_to_dict(conn.execute("SELECT * FROM transfer_matches WHERE transfer_id = ?", (transfer_id,)).fetchone())
        if not tr:
            raise HTTPException(status_code=404, detail="Transfer match not found")
        now = utc_now()
        conn.execute(
            "UPDATE transfer_matches SET officer_decision = ?, decision_note = ?, decided_by = ?, decided_at = ? WHERE transfer_id = ?",
            (payload.officer_decision, payload.decision_note, payload.decided_by, now, transfer_id),
        )
        if payload.officer_decision == "CONFIRMED_TRANSFER":
            conn.execute(
                "UPDATE transactions SET category = 'FAMILY_OR_OWN_TRANSFER', review_status = 'CONFIRMED', updated_at = ? WHERE transaction_id = ?",
                (now, tr["source_transaction_id"]),
            )
        elif payload.officer_decision == "NOT_TRANSFER":
            conn.execute(
                "UPDATE transactions SET category = 'UNKNOWN', is_own_account_hint = 0, review_status = 'PENDING_REVIEW', updated_at = ? WHERE transaction_id = ? AND category = 'FAMILY_OR_OWN_TRANSFER'",
                (now, tr["source_transaction_id"]),
            )
        analytics = refresh_cashflow_and_analytics(conn, tr["borrower_id"])
        log_audit(conn, tr["borrower_id"], "TRANSFER_DECISION", payload.decided_by, f"Transfer {transfer_id} marked {payload.officer_decision}.", source_ref=transfer_id)
        return {
            "transfer_id": transfer_id,
            "officer_decision": payload.officer_decision,
            "cashflow_totals": analytics["cashflow"]["totals"],
        }


# ---------------------------------------------------------------------------
# Cash Flow, Seasonality & Business Profile
# ---------------------------------------------------------------------------
@protected_api.get("/api/borrowers/{borrower_id}/cashflow")
def get_cashflow(borrower_id: str, start: str | None = None, end: str | None = None) -> dict[str, Any]:
    with get_conn() as conn:
        b = _get_borrower_or_404(conn, borrower_id)
        txns = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE borrower_id = ?", (borrower_id,)).fetchall())
        return compute_cashflow(txns, period_start=start or b.get("record_period_start") or None, period_end=end or b.get("record_period_end") or None)


@protected_api.get("/api/borrowers/{borrower_id}/seasonality")
def get_seasonality(borrower_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        b = _get_borrower_or_404(conn, borrower_id)
        txns = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE borrower_id = ?", (borrower_id,)).fetchall())
        cf = compute_cashflow(txns, period_start=b.get("record_period_start") or None, period_end=b.get("record_period_end") or None)
        return compute_seasonality(txns, cf)


@protected_api.get("/api/borrowers/{borrower_id}/profile")
def get_business_profile(borrower_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        row = row_to_dict(conn.execute("SELECT * FROM business_profiles WHERE borrower_id = ?", (borrower_id,)).fetchone())
        if not row:
            analytics = refresh_cashflow_and_analytics(conn, borrower_id)
            return analytics["profile"]
        for k in ("major_receipt_sources", "recurring_expenses", "customer_references", "supplier_references", "asset_evidence"):
            row[k] = loads(row.get(k), [])
        row["document_coverage"] = loads(row.get("document_coverage_json"), {})
        row["activity_comparison"] = loads(row.get("activity_comparison_json"), [])
        return row


# ---------------------------------------------------------------------------
# Evidence Gaps & Officer Queries + Guarded Q&A
# ---------------------------------------------------------------------------
@protected_api.get("/api/borrowers/{borrower_id}/gaps")
def list_gaps(borrower_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        return rows_to_dicts(
            conn.execute("SELECT * FROM evidence_gaps WHERE borrower_id = ? ORDER BY CASE severity WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 ELSE 3 END, identified_at DESC", (borrower_id,)).fetchall()
        )


@protected_api.patch("/api/gaps/{gap_id}")
def resolve_gap(gap_id: str, payload: GapResolution) -> dict[str, Any]:
    with get_conn() as conn:
        g = row_to_dict(conn.execute("SELECT * FROM evidence_gaps WHERE gap_id = ?", (gap_id,)).fetchone())
        if not g:
            raise HTTPException(status_code=404, detail="Gap not found")
        conn.execute(
            "UPDATE evidence_gaps SET review_status = ?, officer_remarks = ?, resolved_by = ?, updated_at = ? WHERE gap_id = ?",
            (payload.review_status, payload.officer_remarks, payload.resolved_by, utc_now(), gap_id),
        )
        log_audit(conn, g["borrower_id"], "GAP_REVIEWED", payload.resolved_by, f"Gap {gap_id} ({g['gap_type']}) marked {payload.review_status}.", source_ref=gap_id)
        return dict(conn.execute("SELECT * FROM evidence_gaps WHERE gap_id = ?", (gap_id,)).fetchone())


@protected_api.get("/api/borrowers/{borrower_id}/questions")
def list_questions(borrower_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        qs = rows_to_dicts(conn.execute("SELECT * FROM officer_questions WHERE borrower_id = ? ORDER BY CASE priority WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 ELSE 3 END", (borrower_id,)).fetchall())
        for q in qs:
            q["citations"] = loads(q.get("kb_citations_json"), [])
            q["responses"] = rows_to_dicts(conn.execute("SELECT * FROM officer_responses WHERE question_id = ? ORDER BY created_at DESC", (q["question_id"],)).fetchall())
        return qs


@protected_api.post("/api/questions/{question_id}/respond")
def respond_question(question_id: str, payload: QuestionResponseBody) -> dict[str, Any]:
    with get_conn() as conn:
        q = row_to_dict(conn.execute("SELECT * FROM officer_questions WHERE question_id = ?", (question_id,)).fetchone())
        if not q:
            raise HTTPException(status_code=404, detail="Question not found")
        rid = new_id("RESP")
        now = utc_now()
        conn.execute(
            "INSERT INTO officer_responses (response_id, question_id, borrower_id, response_text, responded_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (rid, question_id, q["borrower_id"], payload.response_text, payload.responded_by, now),
        )
        conn.execute("UPDATE officer_questions SET resolution_status = ? WHERE question_id = ?", (payload.resolution_status, question_id))
        log_audit(conn, q["borrower_id"], "OFFICER_QUESTION_ANSWERED", payload.responded_by, f"Answered officer question {question_id}.", source_ref=question_id)
        return {"response_id": rid, "question_id": question_id, "resolution_status": payload.resolution_status}


@protected_api.get("/api/assistant/messages")
def get_assistant_messages(borrower_id: str | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if borrower_id:
            _get_borrower_or_404(conn, borrower_id)
        return list_chat_messages(conn, borrower_id)


@protected_api.delete("/api/assistant/messages")
def delete_assistant_messages(borrower_id: str | None = None) -> dict[str, Any]:
    with get_conn() as conn:
        if borrower_id:
            _get_borrower_or_404(conn, borrower_id)
        deleted = clear_chat_messages(conn, borrower_id)
        log_audit(conn, borrower_id, "CHAT_CLEARED", "OFFICER", f"Cleared {deleted} chat message(s).", source_ref=borrower_id or "GLOBAL")
        return {"deleted": deleted, "borrower_id": borrower_id}


@protected_api.post("/api/assistant/ask")
async def ask_guarded_assistant(payload: OfficerAskRequest) -> dict[str, Any]:
    with get_conn() as conn:
        if payload.borrower_id:
            _get_borrower_or_404(conn, payload.borrower_id)
        res = await handle_chatbot_turn(conn, payload.question, payload.borrower_id)
        log_audit(
            conn,
            payload.borrower_id,
            "GUARDRAIL_REFUSAL" if res["refused"] else "ASSISTANT_QUERY",
            "POLICY_GATE" if res["refused"] else "AGENT_D_CHATBOT",
            (
                f"Blocked prohibited request ({res['violation_type']}): {payload.question[:120]}"
                if res["refused"]
                else f"Chatbot answered evidence question ({res['mode_used']}): {payload.question[:120]}"
            ),
            source_ref=",".join(res.get("citations", [])),
        )
        return res


# ---------------------------------------------------------------------------
# Scenario Comparison (Always UNVERIFIED)
# ---------------------------------------------------------------------------
@protected_api.get("/api/borrowers/{borrower_id}/scenarios")
def list_scenarios(borrower_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        rows = rows_to_dicts(conn.execute("SELECT * FROM scenarios WHERE borrower_id = ? ORDER BY created_at DESC", (borrower_id,)).fetchall())
        for r in rows:
            r["included_txn_ids"] = loads(r.get("included_txn_ids_json"), [])
            r["excluded_txn_ids"] = loads(r.get("excluded_txn_ids_json"), [])
            r["baseline_snapshot"] = loads(r.get("baseline_snapshot_json"), {})
            r["scenario_snapshot"] = loads(r.get("scenario_snapshot_json"), {})
            r["delta_snapshot"] = loads(r.get("delta_snapshot_json"), {})
        return rows


@protected_api.post("/api/borrowers/{borrower_id}/scenarios")
def create_scenario(borrower_id: str, payload: ScenarioCreate) -> dict[str, Any]:
    with get_conn() as conn:
        b = _get_borrower_or_404(conn, borrower_id)
        txns = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE borrower_id = ?", (borrower_id,)).fetchall())
        p_start = payload.period_start or b.get("record_period_start") or None
        p_end = payload.period_end or b.get("record_period_end") or None
        baseline = compute_cashflow(txns, period_start=p_start, period_end=p_end)
        scenario = compute_cashflow(
            txns,
            period_start=p_start,
            period_end=p_end,
            extra_include_ids=set(payload.included_txn_ids),
            extra_exclude_ids=set(payload.excluded_txn_ids),
        )
        delta = compute_scenario_delta(baseline, scenario)
        sid = new_id("SCN")
        now = utc_now()
        conn.execute(
            """
            INSERT INTO scenarios (
                scenario_id, borrower_id, name, description, label_banner,
                period_start, period_end, included_txn_ids_json, excluded_txn_ids_json,
                baseline_snapshot_json, scenario_snapshot_json, delta_snapshot_json,
                created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sid, borrower_id, payload.name, payload.description, SCENARIO_BANNER,
                p_start, p_end, dumps(payload.included_txn_ids), dumps(payload.excluded_txn_ids),
                dumps(baseline["totals"]), dumps(scenario["totals"]), dumps(delta),
                payload.created_by, now,
            ),
        )
        log_audit(conn, borrower_id, "SCENARIO_CREATED", payload.created_by, f"Created UNVERIFIED scenario '{payload.name}' (original records unaltered).", source_ref=sid)
        return {
            "scenario_id": sid,
            "name": payload.name,
            "label_banner": SCENARIO_BANNER,
            "baseline_snapshot": baseline["totals"],
            "scenario_snapshot": scenario["totals"],
            "delta_snapshot": delta,
            "included_txn_ids": payload.included_txn_ids,
            "excluded_txn_ids": payload.excluded_txn_ids,
        }


@protected_api.delete("/api/scenarios/{scenario_id}")
def delete_scenario(scenario_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        row = row_to_dict(conn.execute("SELECT borrower_id FROM scenarios WHERE scenario_id = ?", (scenario_id,)).fetchone())
        if not row:
            raise HTTPException(status_code=404, detail="Scenario not found")
        conn.execute("DELETE FROM scenarios WHERE scenario_id = ?", (scenario_id,))
        log_audit(conn, row["borrower_id"], "SCENARIO_DELETED", "OFFICER", f"Deleted scenario {scenario_id}.", source_ref=scenario_id)
        return {"deleted": scenario_id}


# ---------------------------------------------------------------------------
# Cited RAG Knowledge Base
# ---------------------------------------------------------------------------
@protected_api.get("/api/knowledge")
def list_knowledge_base() -> list[dict[str, Any]]:
    with get_conn() as conn:
        docs = rows_to_dicts(conn.execute("SELECT * FROM knowledge_documents ORDER BY doc_code").fetchall())
        for d in docs:
            versions = rows_to_dicts(conn.execute("SELECT * FROM knowledge_versions WHERE doc_code = ? ORDER BY version DESC", (d["doc_code"],)).fetchall())
            for v in versions:
                v["chunks"] = rows_to_dicts(conn.execute("SELECT chunk_id, rule_id, heading, content, status FROM knowledge_chunks WHERE kb_doc_id = ? ORDER BY rule_id", (v["kb_doc_id"],)).fetchall())
            d["versions"] = versions
        return docs


@protected_api.post("/api/knowledge")
def add_knowledge_document(payload: KBCreateRequest) -> dict[str, Any]:
    with get_conn() as conn:
        if payload.supersede_previous:
            conn.execute(
                "UPDATE knowledge_versions SET status = 'SUPERSEDED', superseded_by = ? WHERE doc_code = ? AND status = 'ACTIVE'",
                (f"{payload.doc_code}@{payload.version}", payload.doc_code),
            )
            conn.execute(
                "UPDATE knowledge_chunks SET status = 'SUPERSEDED' WHERE doc_code = ? AND status = 'ACTIVE'",
                (payload.doc_code,),
            )
        meta, chunks = parse_markdown_kb(payload.content, fallback_code=payload.doc_code)
        meta.update({
            "doc_code": payload.doc_code,
            "title": payload.title,
            "version": payload.version,
            "status": payload.status.upper(),
        })
        kb_doc_id = upsert_kb_document(conn, meta, payload.content, chunks)
        log_audit(conn, None, "KB_UPDATED", "OFFICER", f"Uploaded knowledge document {kb_doc_id} ({meta['status']}).", source_ref=kb_doc_id)
        return {"kb_doc_id": kb_doc_id, "chunks_indexed": len(chunks), "status": meta["status"]}


@protected_api.post("/api/knowledge/search")
def search_knowledge_base(payload: KBSearchRequest) -> list[dict[str, Any]]:
    with get_conn() as conn:
        return retrieve_rules(conn, payload.query, top_k=payload.top_k, include_superseded=payload.include_superseded)


# ---------------------------------------------------------------------------
# Financial Reports (PDF, Excel, CSV)
# ---------------------------------------------------------------------------
@protected_api.get("/api/borrowers/{borrower_id}/reports")
def list_reports(borrower_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        _get_borrower_or_404(conn, borrower_id)
        rows = rows_to_dicts(conn.execute("SELECT * FROM generated_reports WHERE borrower_id = ? ORDER BY generated_at DESC", (borrower_id,)).fetchall())
        for r in rows:
            r["summary"] = loads(r.get("summary_json"), {})
        return rows


@protected_api.post("/api/borrowers/{borrower_id}/reports")
def generate_report(borrower_id: str, format: str = Query("pdf")) -> dict[str, Any]:
    fmt = format.lower()
    if fmt not in {"pdf", "xlsx", "csv"}:
        raise HTTPException(status_code=400, detail="Format must be pdf, xlsx, or csv.")
    with get_conn() as conn:
        bundle = _build_borrower_bundle(conn, borrower_id)
        report_id = new_id("RPT")
        filename = f"RuralFin_{borrower_id}_{report_id}.{fmt}"
        out_path = REPORTS_DIR / filename
        if fmt == "pdf":
            generate_pdf_report(bundle, out_path)
        elif fmt == "xlsx":
            generate_excel_report(bundle, out_path)
        else:
            generate_csv_report(bundle, out_path)

        now = utc_now()
        summary = {
            "total_inflow": bundle["cashflow"]["totals"]["total_inflow"],
            "total_outflow": bundle["cashflow"]["totals"]["total_outflow"],
            "reconciliation_status": bundle["cashflow"]["reconciliation"]["status"],
            "transactions_count": len(bundle["transactions"]),
            "disclaimer": REPORT_DISCLAIMER,
        }
        conn.execute(
            """
            INSERT INTO generated_reports (
                report_id, borrower_id, format, file_name, file_path,
                generated_by, officer_review_status, summary_json, generated_at
            ) VALUES (?, ?, ?, ?, ?, 'Bank Officer', ?, ?, ?)
            """,
            (report_id, borrower_id, fmt, filename, str(out_path), bundle["borrower"]["case_status"], dumps(summary), now),
        )
        log_audit(conn, borrower_id, "REPORT_GENERATED", "OFFICER", f"Generated {fmt.upper()} report {filename}.", source_ref=report_id)
        return {"report_id": report_id, "borrower_id": borrower_id, "format": fmt, "file_name": filename, "download_url": f"/api/reports/{report_id}/download", "summary": summary, "generated_at": now}


@protected_api.get("/api/reports/{report_id}/download")
def download_report(report_id: str) -> FileResponse:
    with get_conn() as conn:
        r = row_to_dict(conn.execute("SELECT file_path, file_name, format FROM generated_reports WHERE report_id = ?", (report_id,)).fetchone())
    if not r or not Path(r["file_path"]).exists():
        raise HTTPException(status_code=404, detail="Report file not found")
    media = {
        "pdf": "application/pdf",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "csv": "text/csv",
    }.get(r["format"], "application/octet-stream")
    return FileResponse(r["file_path"], filename=r["file_name"], media_type=media)


# ---------------------------------------------------------------------------
# Audit Trail & 24-Case Evaluation
# ---------------------------------------------------------------------------
@protected_api.get("/api/audit")
def list_audit_logs(borrower_id: str | None = None, event_type: str | None = None, limit: int = 120) -> list[dict[str, Any]]:
    with get_conn() as conn:
        clauses = ["1=1"]
        args: list[Any] = []
        if borrower_id:
            clauses.append("borrower_id = ?")
            args.append(borrower_id)
        if event_type:
            clauses.append("event_type = ?")
            args.append(event_type)
        args.append(min(limit, 500))
        rows = rows_to_dicts(conn.execute(f"SELECT * FROM audit_logs WHERE {' AND '.join(clauses)} ORDER BY created_at DESC LIMIT ?", tuple(args)).fetchall())
        for a in rows:
            a["details"] = loads(a.get("details_json"), {})
        return rows


@protected_api.get("/api/eval/latest")
def get_latest_eval() -> dict[str, Any]:
    with get_conn() as conn:
        row = row_to_dict(conn.execute("SELECT * FROM eval_runs ORDER BY created_at DESC LIMIT 1").fetchone())
        if not row:
            return run_24_case_evaluation(conn)
        return {
            "eval_run_id": row["eval_run_id"],
            "created_at": row["created_at"],
            "metrics": loads(row["metrics_json"], {}),
            "results": loads(row["results_json"], []),
        }


@protected_api.post("/api/eval/run")
def trigger_eval() -> dict[str, Any]:
    with get_conn() as conn:
        return run_24_case_evaluation(conn)


@protected_api.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return {
        "app_name": APP_NAME,
        "safety_banner": SAFETY_BANNER,
        "synthetic_data_only": True,
        "mask_sensitive_identifiers": True,
        "max_upload_size_mb": MAX_UPLOAD_SIZE_MB,
        "allowed_extensions": sorted(ALLOWED_UPLOAD_EXTENSIONS),
        "llm": get_llm_status(),
        "ocr_tesseract_available": bool(find_tesseract_binary()),
        "database_backend": "SQLite (PostgreSQL-compatible normalized schema)",
        "auth_enabled": True,
        "max_authorized_members": 8,
    }


# Register all authenticated API routes under global Bearer-token enforcement
app.include_router(protected_api)

# Unified production hosting: serve built React frontend (frontend/dist) if present
_FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    _ASSETS_DIR = _FRONTEND_DIST / "assets"
    if _ASSETS_DIR.exists():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS_DIR)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found")
        candidate = _FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(_FRONTEND_DIST / "index.html"))
