"""Multi-Agent Coordinator & four specialised operational agents.

Implements a strict state-machine orchestration pipeline:
  COORDINATOR
    -> AGENT_A_EXTRACTION     (multi-format parse, OCR, Telugu/English norm)
    -> AGENT_B_CLASSIFICATION (8-category classification + KB citations + 3-state dup & transfer detection)
    -> AGENT_C_CASHFLOW       (deterministic Decimal cash-flow, reconciliation, seasonality, gap analysis)
    -> AGENT_D_STORY_QUERY    (evidence-backed business profile, officer queries, story summary)

Zero private chain-of-thought is stored. Every action records structured provenance.
"""
from __future__ import annotations

import sqlite3
import time
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.config import UPLOADS_DIR
from app.db.database import dumps, loads, log_audit, new_id, rows_to_dicts, utc_now
from app.rag.kb_engine import get_rule_citation, retrieve_rules
from app.tools.arithmetic import compute_cashflow, compute_seasonality, fmt_dec, to_dec
from app.tools.doc_parser import parse_document_file
from app.tools.duplicate_matcher import detect_duplicates_and_transfers
from app.tools.gap_checker import detect_evidence_gaps
from app.tools.multilingual_norm import match_lexicon, normalise_description

ZERO = Decimal("0.00")


def _record_run(
    conn: sqlite3.Connection,
    borrower_id: str,
    agent_name: str,
    task: str,
    status: str,
    input_count: int,
    output_count: int,
    dependencies: list[str],
    review_required: bool,
    summary: str,
    exec_ms: int,
    started_at: str,
    error_message: str | None = None,
) -> str:
    run_id = new_id("RUN")
    conn.execute(
        """
        INSERT INTO agent_runs (
            run_id, borrower_id, agent_name, current_task, status,
            input_count, output_count, dependencies_json, review_required,
            summary_message, execution_ms, error_message, started_at, completed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id, borrower_id, agent_name, task, status,
            input_count, output_count, dumps(dependencies), int(review_required),
            summary, exec_ms, error_message, started_at, utc_now(),
        ),
    )
    conn.execute(
        """
        INSERT INTO workflow_events (
            event_id, borrower_id, run_id, stage, event_status,
            message, metadata_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            new_id("EVT"), borrower_id, run_id, agent_name, status,
            summary, dumps({"input_count": input_count, "output_count": output_count}), utc_now(),
        ),
    )
    return run_id


def classify_single_transaction(
    conn: sqlite3.Connection,
    txn: dict[str, Any],
    borrower: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify one transaction into the 8 required categories with KB citations.

    NEVER infers purpose from amount alone (KB-001@v2#R-CAT-01).
    """
    orig = txn.get("original_description") or ""
    norm = txn.get("normalised_description") or ""
    combined = f"{orig} {norm}".strip()
    low = combined.lower()
    direction = txn.get("direction", "UNKNOWN")
    is_handwritten = bool(txn.get("is_handwritten"))
    extraction_conf = float(txn.get("extraction_confidence", 1.0))

    # Ambiguous / missing description always stays UNKNOWN
    if (
        not orig.strip()
        or orig.strip() in {"?", "-", "???", "[Empty description]"}
        or any(p in low for p in ("no purpose", "purpose missing", "unclear", "unlabelled", "illegible", "dabbulu vachayi", "డబ్బులు వచ్చాయి"))
    ):
        cite = get_rule_citation(conn, "R-CAT-09") or get_rule_citation(conn, "R-TEL-06")
        return {
            "category": "UNKNOWN",
            "confidence": 0.28,
            "explanation": (
                "Insufficient description or unclear handwritten note; purpose cannot be determined "
                "from amount alone. Kept as UNKNOWN for officer clarification."
            ),
            "seasonality_tag": None,
            "citations": [cite] if cite else [],
            "review_status": "PENDING_REVIEW",
        }

    # Check multilingual lexicon match first
    lex = match_lexicon(combined)
    if lex:
        cat = lex["category"]
        # Enforce direction consistency: EXPENSE if explicit OUTFLOW and not an own transfer
        if direction == "OUTFLOW" and cat in ("BUSINESS_REVENUE", "AGRICULTURE_OR_LIVELIHOOD_RECEIPT", "UNKNOWN"):
            cat = "EXPENSE"
        conf = float(lex["confidence"])
        if is_handwritten and extraction_conf < 0.7:
            conf = min(conf, 0.62)
        if cat == "UNKNOWN":
            conf = min(conf, 0.30)

        primary_cite = get_rule_citation(conn, lex["rule_id"])
        cat_rule_map = {
            "BUSINESS_REVENUE": "R-CAT-02",
            "AGRICULTURE_OR_LIVELIHOOD_RECEIPT": "R-CAT-03",
            "FAMILY_OR_OWN_TRANSFER": "R-CAT-04",
            "SUBSIDY_OR_BENEFIT": "R-CAT-05",
            "LOAN_OR_ADVANCE": "R-CAT-06",
            "ASSET_SALE": "R-CAT-07",
            "EXPENSE": "R-CAT-08",
            "UNKNOWN": "R-CAT-09",
        }
        cat_cite = get_rule_citation(conn, cat_rule_map.get(cat, "R-CAT-09"))
        cites = [c for c in (primary_cite, cat_cite) if c]
        # Deduplicate by citation key
        uniq_cites: list[dict[str, Any]] = []
        seen_k: set[str] = set()
        for c in cites:
            if c["citation"] not in seen_k:
                seen_k.add(c["citation"])
                uniq_cites.append(c)

        explanation = (
            f"Classified as {cat} because source text mentions '{lex['matched_term']}' "
            f"({lex['english']}). Category is derived from description and context, never amount alone."
        )
        return {
            "category": cat,
            "confidence": round(conf, 2),
            "explanation": explanation,
            "seasonality_tag": lex.get("seasonality_hint"),
            "citations": uniq_cites,
            "review_status": "PENDING_REVIEW" if (conf < 0.75 or cat == "UNKNOWN") else "AUTO_CLASSIFIED",
        }

    # RAG retrieval fallback for descriptions not directly in lexicon
    rag_hits = retrieve_rules(conn, combined, top_k=2, include_superseded=False)
    rule_cite = None
    if rag_hits:
        top = rag_hits[0]
        rule_cite = {
            "kb_doc_id": top["kb_doc_id"],
            "doc_code": top["doc_code"],
            "version": top["version"],
            "rule_id": top["rule_id"],
            "heading": top["heading"],
            "excerpt": top["content"][:220],
            "citation": top["citation"],
        }

    # Outflow with clear vendor/payment context defaults to EXPENSE with moderate confidence
    if direction == "OUTFLOW":
        exp_cite = get_rule_citation(conn, "R-CAT-08")
        return {
            "category": "EXPENSE",
            "confidence": 0.70,
            "explanation": "Outgoing debit entry classified as EXPENSE pending description verification against supporting bill.",
            "seasonality_tag": None,
            "citations": [c for c in (exp_cite, rule_cite) if c][:2],
            "review_status": "PENDING_REVIEW",
        }

    # Inflow with NO description evidence MUST be UNKNOWN — NEVER infer from amount alone!
    unknown_cite = get_rule_citation(conn, "R-CAT-09")
    no_amt_cite = get_rule_citation(conn, "R-CAT-01")
    return {
        "category": "UNKNOWN",
        "confidence": 0.30,
        "explanation": (
            "Description does not establish a documented transaction purpose. Per rule R-CAT-01, "
            "amount alone is never used to infer business income; marked UNKNOWN for officer review."
        ),
        "seasonality_tag": None,
        "citations": [c for c in (unknown_cite, no_amt_cite) if c],
        "review_status": "PENDING_REVIEW",
    }


def extract_document_to_db(conn: sqlite3.Connection, document_id: str) -> dict[str, Any]:
    """Run Agent A parser + OCR on a single uploaded document."""
    doc_row = conn.execute("SELECT * FROM documents WHERE document_id = ?", (document_id,)).fetchone()
    if not doc_row:
        return {"error": "Document not found"}
    doc = dict(doc_row)
    borrower_id = doc["borrower_id"]
    file_path = Path(doc["stored_path"])
    preprocess_dir = UPLOADS_DIR / "preprocessed" / borrower_id
    preprocess_dir.mkdir(parents=True, exist_ok=True)

    parsed = parse_document_file(file_path, doc["original_filename"], preprocess_dir)
    now = utc_now()

    # Clear prior extracted rows only when reprocessing the same document (preserve officer overrides if separate)
    conn.execute("DELETE FROM document_pages WHERE document_id = ?", (document_id,))
    conn.execute("DELETE FROM extracted_text WHERE document_id = ?", (document_id,))

    page_id_map: dict[int, str] = {}
    for pm in parsed["page_meta"]:
        pid = new_id("PG")
        page_id_map[pm["page_number"]] = pid
        conn.execute(
            """
            INSERT INTO document_pages (
                page_id, document_id, borrower_id, page_number, image_path,
                preprocessed_path, width, height, ocr_confidence, readability_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pid, document_id, borrower_id, pm["page_number"],
                str(file_path) if doc["file_ext"] in {".jpg", ".jpeg", ".png", ".webp"} else None,
                pm.get("preprocessed_path"),
                pm.get("width"),
                pm.get("height"),
                pm.get("ocr_confidence", parsed["ocr_confidence"]),
                pm.get("readability_status", "OK"),
                now,
            ),
        )

    for line in parsed["raw_lines"]:
        norm = normalise_description(line["text"])
        conn.execute(
            """
            INSERT INTO extracted_text (
                text_id, document_id, page_id, borrower_id, line_ref,
                original_text, detected_language, normalised_english,
                confidence, is_handwritten, is_corrected, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                new_id("TXT"), document_id, page_id_map.get(line.get("page", 1)),
                borrower_id, line.get("line_ref", "line:1"),
                line["text"], norm["detected_language"], norm["normalised_english"],
                float(line.get("confidence", parsed["ocr_confidence"])),
                int(parsed["is_handwritten"]),
                now,
            ),
        )

    # Remove previously auto-extracted (unconfirmed) txns for this document before re-inserting
    conn.execute(
        "DELETE FROM transactions WHERE document_id = ? AND review_status NOT IN ('CONFIRMED', 'OVERRIDDEN')",
        (document_id,),
    )
    existing_refs = {
        (r["source_ref"], r["original_description"])
        for r in conn.execute(
            "SELECT source_ref, original_description FROM transactions WHERE document_id = ?",
            (document_id,),
        ).fetchall()
    }

    inserted_txns = 0
    for t in parsed["transactions"]:
        key = (t["source_ref"], t["original_description"])
        if key in existing_refs:
            continue
        conn.execute(
            """
            INSERT INTO transactions (
                transaction_id, borrower_id, document_id, page_number, source_ref,
                original_description, normalised_description, detected_language,
                raw_date_text, txn_date, month_key, raw_amount_text, amount_decimal,
                direction, reference_id, masked_account_ref, counterparty,
                is_own_account_hint, is_handwritten, extraction_confidence,
                validation_warnings, category, review_status, duplicate_state,
                is_excluded_from_totals, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'UNKNOWN', 'PENDING_REVIEW', 'UNIQUE', 0, ?, ?)
            """,
            (
                new_id("TXN"), borrower_id, document_id,
                t["page_number"], t["source_ref"],
                t["original_description"], t["normalised_description"], t["detected_language"],
                t["raw_date_text"], t["txn_date"], t["month_key"],
                t["raw_amount_text"], t["amount_decimal"], t["direction"],
                t["reference_id"], t["masked_account_ref"], t["counterparty"],
                t["is_own_account_hint"], t["is_handwritten"], t["extraction_confidence"],
                dumps(t["validation_warnings"]),
                now, now,
            ),
        )
        inserted_txns += 1

    status = "EXTRACTED"
    if not parsed["raw_lines"] or parsed["ocr_confidence"] < 0.35:
        status = "UNREADABLE"
    elif parsed["ocr_confidence"] < 0.72 or parsed["is_handwritten"]:
        status = "NEEDS_REVIEW"

    doc_category = doc["officer_category_override"] or parsed["document_category"]
    conn.execute(
        """
        UPDATE documents
        SET document_category = ?, processing_status = ?, ocr_engine_used = ?,
            ocr_confidence = ?, language_detected = ?, page_count = ?,
            processed_at = ?
        WHERE document_id = ?
        """,
        (
            doc_category, status, parsed["ocr_engine_used"],
            parsed["ocr_confidence"], parsed["language_detected"], parsed["page_count"],
            now, document_id,
        ),
    )

    log_audit(
        conn, borrower_id,
        "OCR_EXTRACTION",
        "AGENT_A_EXTRACTION",
        (
            f"Extracted {inserted_txns} txn(s) from {doc['original_filename']} using "
            f"{parsed['ocr_engine_used']} (conf={parsed['ocr_confidence']:.2f})"
        ),
        source_ref=document_id,
        details={"warnings": parsed["warnings"]},
    )
    return {
        "document_id": document_id,
        "status": status,
        "transactions_extracted": inserted_txns,
        "ocr_confidence": parsed["ocr_confidence"],
        "ocr_engine_used": parsed["ocr_engine_used"],
        "warnings": parsed["warnings"],
    }


def refresh_cashflow_and_analytics(conn: sqlite3.Connection, borrower_id: str) -> dict[str, Any]:
    """Deterministically recompute monthly cashflow, seasonality, business profile, and gaps."""
    borrower = dict(conn.execute("SELECT * FROM borrowers WHERE borrower_id = ?", (borrower_id,)).fetchone())
    docs = rows_to_dicts(conn.execute("SELECT * FROM documents WHERE borrower_id = ?", (borrower_id,)).fetchall())
    txns = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE borrower_id = ?", (borrower_id,)).fetchall())
    dups = rows_to_dicts(conn.execute("SELECT * FROM duplicate_matches WHERE borrower_id = ?", (borrower_id,)).fetchall())
    for d in dups:
        d["evidence"] = loads(d.get("evidence_json"), {})

    cf = compute_cashflow(
        txns,
        period_start=borrower.get("record_period_start") or None,
        period_end=borrower.get("record_period_end") or None,
    )
    now = utc_now()

    conn.execute("DELETE FROM monthly_cashflow WHERE borrower_id = ?", (borrower_id,))
    for m in cf["monthly"]:
        conn.execute(
            """
            INSERT INTO monthly_cashflow (
                cashflow_id, borrower_id, month_key, is_missing_month,
                total_inflow, total_outflow, net_observed_movement,
                business_revenue, agri_livelihood, family_own_transfer,
                subsidy_benefit, loan_advance, asset_sale, expense_total,
                unknown_amount, transaction_count, excluded_dup_count,
                contributing_txn_ids, computed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id("CF"), borrower_id, m["month_key"], int(m["is_missing_month"]),
                m["total_inflow"], m["total_outflow"], m["net_observed_movement"],
                m["business_revenue"], m["agri_livelihood"], m["family_own_transfer"],
                m["subsidy_benefit"], m["loan_advance"], m["asset_sale"], m["expense_total"],
                m["unknown_amount"], m["transaction_count"], m["excluded_dup_count"],
                dumps(m["contributing_txn_ids"]), now,
            ),
        )

    season = compute_seasonality(txns, cf)
    conn.execute("DELETE FROM seasonal_patterns WHERE borrower_id = ?", (borrower_id,))
    for pat in season["patterns"]:
        conn.execute(
            """
            INSERT INTO seasonal_patterns (
                pattern_id, borrower_id, pattern_label, pattern_category,
                title, description, months_json, total_amount,
                transaction_ids_json, caveat, computed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_id("SEA"), borrower_id, pat["pattern_label"], pat["pattern_category"],
                pat["title"], pat["description"], dumps(pat["months"]), pat["total_amount"],
                dumps(pat["transaction_ids"]), pat["caveat"], now,
            ),
        )

    # Preserve resolved gaps; rebuild OPEN gaps fresh
    existing_resolved = {
        (r["gap_type"], r["transaction_id"], r["document_id"], r["month_key"])
        for r in conn.execute(
            "SELECT gap_type, transaction_id, document_id, month_key FROM evidence_gaps "
            "WHERE borrower_id = ? AND review_status IN ('REVIEWED', 'RESOLVED')",
            (borrower_id,),
        ).fetchall()
    }
    conn.execute(
        "DELETE FROM evidence_gaps WHERE borrower_id = ? AND review_status = 'OPEN'",
        (borrower_id,),
    )
    new_gaps = detect_evidence_gaps(borrower, docs, txns, dups, cf)
    for g in new_gaps:
        gkey = (g["gap_type"], g["transaction_id"], g["document_id"], g["month_key"])
        if gkey in existing_resolved:
            continue
        conn.execute(
            """
            INSERT INTO evidence_gaps (
                gap_id, borrower_id, gap_type, severity, description,
                suggested_clarification, document_id, transaction_id,
                month_key, review_status, identified_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?, ?)
            """,
            (
                new_id("GAP"), borrower_id, g["gap_type"], g["severity"],
                g["description"], g["suggested_clarification"],
                g["document_id"], g["transaction_id"], g["month_key"], now, now,
            ),
        )

    # Rebuild Business Activity Profile strictly from observed evidence
    profile = _build_business_profile(borrower, docs, txns, cf, season)
    conn.execute(
        """
        INSERT INTO business_profiles (
            profile_id, borrower_id, enterprise_type, declared_occupation,
            operating_period, major_receipt_sources, recurring_expenses,
            customer_references, supplier_references, asset_evidence,
            seasonal_summary, document_coverage_json, activity_comparison_json,
            narrative_summary, generated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(borrower_id) DO UPDATE SET
            enterprise_type = excluded.enterprise_type,
            major_receipt_sources = excluded.major_receipt_sources,
            recurring_expenses = excluded.recurring_expenses,
            customer_references = excluded.customer_references,
            supplier_references = excluded.supplier_references,
            asset_evidence = excluded.asset_evidence,
            seasonal_summary = excluded.seasonal_summary,
            document_coverage_json = excluded.document_coverage_json,
            activity_comparison_json = excluded.activity_comparison_json,
            narrative_summary = excluded.narrative_summary,
            generated_at = excluded.generated_at
        """,
        (
            new_id("PROF"), borrower_id, profile["enterprise_type"],
            profile["declared_occupation"], profile["operating_period"],
            dumps(profile["major_receipt_sources"]), dumps(profile["recurring_expenses"]),
            dumps(profile["customer_references"]), dumps(profile["supplier_references"]),
            dumps(profile["asset_evidence"]), profile["seasonal_summary"],
            dumps(profile["document_coverage"]), dumps(profile["activity_comparison"]),
            profile["narrative_summary"], now,
        ),
    )

    return {"cashflow": cf, "seasonality": season, "gap_count": len(new_gaps), "profile": profile}


def _build_business_profile(
    borrower: dict[str, Any],
    docs: list[dict[str, Any]],
    txns: list[dict[str, Any]],
    cf: dict[str, Any],
    season: dict[str, Any],
) -> dict[str, Any]:
    active = [t for t in txns if not bool(t.get("is_excluded_from_totals", 0))]
    receipts: dict[str, Decimal] = {}
    expenses: dict[str, Decimal] = {}
    customers: list[dict[str, str]] = []
    suppliers: list[dict[str, str]] = []
    assets: list[dict[str, str]] = []
    seen_c: set[str] = set()
    seen_s: set[str] = set()

    for t in active:
        amt = to_dec(t.get("amount_decimal"))
        cat = t["category"]
        cp = (t.get("counterparty") or "").strip()
        if cat in ("BUSINESS_REVENUE", "AGRICULTURE_OR_LIVELIHOOD_RECEIPT"):
            key = t.get("seasonality_tag") or cat
            receipts[key] = receipts.get(key, ZERO) + amt
            if cp and cp not in seen_c:
                seen_c.add(cp)
                customers.append({"name": cp, "transaction_id": t["transaction_id"], "category": cat})
        elif cat == "EXPENSE":
            label = (t.get("normalised_description") or t.get("original_description") or "Expense")[:45]
            expenses[label] = expenses.get(label, ZERO) + amt
            if cp and cp not in seen_s:
                seen_s.add(cp)
                suppliers.append({"name": cp, "transaction_id": t["transaction_id"]})
        elif cat == "ASSET_SALE":
            assets.append({
                "transaction_id": t["transaction_id"],
                "date": t.get("txn_date") or "",
                "amount": fmt_dec(amt),
                "description": t.get("original_description", ""),
            })

    declared = loads(borrower.get("declared_activities"), [])
    comparison: list[dict[str, Any]] = []
    if borrower.get("dairy_activity"):
        dairy_txns = [t["transaction_id"] for t in active if t.get("seasonality_tag") == "RECURRING_DAIRY"]
        comparison.append({
            "activity": f"Dairy: {borrower['dairy_activity']}",
            "support_status": "SUPPORTED" if len(dairy_txns) >= 2 else ("PARTIALLY_SUPPORTED" if dairy_txns else "UNSUPPORTED"),
            "evidence_count": len(dairy_txns),
            "transaction_ids": dairy_txns,
        })
    if borrower.get("agriculture_activity"):
        agri_txns = [t["transaction_id"] for t in active if t.get("category") == "AGRICULTURE_OR_LIVELIHOOD_RECEIPT" and t.get("seasonality_tag") != "RECURRING_DAIRY"]
        comparison.append({
            "activity": f"Agriculture: {borrower['agriculture_activity']}",
            "support_status": "SUPPORTED" if len(agri_txns) >= 2 else ("PARTIALLY_SUPPORTED" if agri_txns else "UNSUPPORTED"),
            "evidence_count": len(agri_txns),
            "transaction_ids": agri_txns,
        })
    if not comparison or any(d for d in declared if "dairy" not in str(d).lower() and "farm" not in str(d).lower() and "crop" not in str(d).lower()):
        biz_txns = [t["transaction_id"] for t in active if t.get("category") == "BUSINESS_REVENUE"]
        comparison.append({
            "activity": f"Business / Activity: {borrower.get('activity_type', '')}",
            "support_status": "SUPPORTED" if len(biz_txns) >= 2 else ("PARTIALLY_SUPPORTED" if biz_txns else "UNSUPPORTED"),
            "evidence_count": len(biz_txns),
            "transaction_ids": biz_txns,
        })

    tot = cf["totals"]
    narrative = (
        f"{borrower['name']} ({borrower['borrower_id']}) is recorded as {borrower['occupation']} "
        f"({borrower['activity_type']}) with {len(docs)} uploaded document(s) covering "
        f"{cf['coverage_ratio']} month(s). Observed reconciled operating/livelihood inflows total "
        f"INR {tot['operating_and_livelihood_inflow']}; non-business inflows (transfers, subsidies, loans, asset sales) "
        f"total INR {tot['non_business_inflows']} and are kept separate; UNKNOWN amounts total "
        f"INR {tot['unknown_amount']}. Missing months: {', '.join(cf['missing_months']) or 'None'}. "
        "This profile summarises documented evidence only and makes no lending recommendation."
    )

    return {
        "enterprise_type": borrower["activity_type"],
        "declared_occupation": borrower["occupation"],
        "operating_period": borrower.get("operating_period") or f"{cf['period_start'] or 'N/A'} to {cf['period_end'] or 'N/A'}",
        "major_receipt_sources": [{"source": k, "total": fmt_dec(v)} for k, v in sorted(receipts.items(), key=lambda x: x[1], reverse=True)],
        "recurring_expenses": [{"item": k, "total": fmt_dec(v)} for k, v in sorted(expenses.items(), key=lambda x: x[1], reverse=True)[:8]],
        "customer_references": customers[:10],
        "supplier_references": suppliers[:10],
        "asset_evidence": assets,
        "seasonal_summary": season["note"],
        "document_coverage": {
            "total_documents": len(docs),
            "covered_months": cf["covered_months"],
            "missing_months": cf["missing_months"],
            "coverage_ratio": cf["coverage_ratio"],
        },
        "activity_comparison": comparison,
        "narrative_summary": narrative,
    }


def generate_officer_questions(conn: sqlite3.Connection, borrower_id: str) -> int:
    """Agent D: generate concise, neutral, evidence-linked officer clarification questions."""
    existing_keys = {
        (r["related_transaction_id"], r["source_document_id"], r["topic"])
        for r in conn.execute(
            "SELECT related_transaction_id, source_document_id, topic FROM officer_questions "
            "WHERE borrower_id = ? AND resolution_status = 'ANSWERED'",
            (borrower_id,),
        ).fetchall()
    }
    conn.execute(
        "DELETE FROM officer_questions WHERE borrower_id = ? AND resolution_status = 'OPEN'",
        (borrower_id,),
    )

    txns = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE borrower_id = ?", (borrower_id,)).fetchall())
    dups = rows_to_dicts(conn.execute("SELECT * FROM duplicate_matches WHERE borrower_id = ? AND officer_decision = 'PENDING'", (borrower_id,)).fetchall())
    gaps = rows_to_dicts(conn.execute("SELECT * FROM evidence_gaps WHERE borrower_id = ? AND review_status = 'OPEN'", (borrower_id,)).fetchall())
    now = utc_now()
    created = 0

    def _add(text: str, reason: str, uncertainty: str, topic: str, priority: str, txn_id=None, doc_id=None, ref="", rule="R-EVI-05"):
        nonlocal created
        if (txn_id, doc_id, topic) in existing_keys:
            return
        cite = get_rule_citation(conn, rule)
        conn.execute(
            """
            INSERT INTO officer_questions (
                question_id, borrower_id, question_text, reason_for_asking,
                uncertainty_reason, topic, priority, related_transaction_id,
                source_document_id, source_ref, kb_citations_json,
                resolution_status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)
            """,
            (
                new_id("Q"), borrower_id, text, reason, uncertainty, topic, priority,
                txn_id, doc_id, ref, dumps([cite] if cite else []), now,
            ),
        )
        created += 1

    # Questions for UNKNOWN & unclear handwritten entries
    for t in txns:
        if t["category"] == "UNKNOWN":
            amt = t.get("amount_decimal") or "unspecified amount"
            _add(
                f"What is the documented source and purpose of the INR {amt} entry on {t.get('txn_date') or 'unspecified date'} ('{t['original_description'][:70]}')?",
                "Transaction lacks sufficient description to assign an operating or non-business category.",
                "Amount alone cannot establish purpose (KB-001@v2#R-CAT-01).",
                "UNKNOWN_INFLOW",
                "HIGH",
                txn_id=t["transaction_id"],
                doc_id=t.get("document_id"),
                ref=t.get("source_ref", ""),
                rule="R-CAT-09",
            )
        elif t["category"] == "ASSET_SALE":
            _add(
                f"Can you confirm whether the INR {t.get('amount_decimal')} entry ('{t['original_description'][:60]}') is a one-time asset sale with supporting bill of sale?",
                "Asset sales must remain separate from recurring business/livelihood receipts.",
                "Supporting sale document helps confirm one-off nature.",
                "ASSET_EVENT",
                "MEDIUM",
                txn_id=t["transaction_id"],
                doc_id=t.get("document_id"),
                ref=t.get("source_ref", ""),
                rule="R-CAT-07",
            )

    # Questions for pending duplicate/conflict matches
    for dm in dups:
        t1 = next((x for x in txns if x["transaction_id"] == dm["primary_transaction_id"]), None)
        t2 = next((x for x in txns if x["transaction_id"] == dm["candidate_transaction_id"]), None)
        if t1 and t2:
            ev = loads(dm.get("evidence_json"), {})
            if ev.get("amount_equal") is False:
                q_text = (
                    f"Can you explain the difference between INR {t1.get('amount_decimal')} ({t1['transaction_id']}) "
                    f"and INR {t2.get('amount_decimal')} ({t2['transaction_id']}) sharing reference {t1.get('reference_id')}?"
                )
            else:
                q_text = (
                    f"Does entry {t2['transaction_id']} (INR {t2.get('amount_decimal')}, {t2.get('source_ref')}) "
                    f"represent the same payment already recorded in {t1['transaction_id']} ({t1.get('source_ref')})?"
                )
            _add(
                q_text,
                dm["matching_reason"],
                f"Match state: {dm['match_state']} (score {dm['similarity_score']}).",
                "DUPLICATE_CHECK",
                "HIGH" if dm["match_state"] == "EXACT_DUPLICATE" else "MEDIUM",
                txn_id=t2["transaction_id"],
                doc_id=t2.get("document_id"),
                ref=f"{t1['transaction_id']} vs {t2['transaction_id']}",
                rule="R-CF-02",
            )

    # Missing months & unsupported declarations
    for g in gaps:
        if g["gap_type"] == "MISSING_MONTH" and g.get("month_key"):
            _add(
                f"Can you provide passbook, cashbook, or UPI records for the missing month {g['month_key']}?",
                "Declared review period contains no records for this month.",
                "Missing months are never filled with estimates.",
                "MISSING_RECORD",
                "HIGH",
                ref=g["month_key"],
                rule="R-DOC-04",
            )
        elif g["gap_type"] == "UNSUPPORTED_DECLARATION":
            _add(
                g["suggested_clarification"] or f"Can you provide supporting evidence for: {g['description']}",
                g["description"],
                "Declared activity lacks supporting documentary records.",
                "UNSUPPORTED_DECLARATION",
                "MEDIUM",
                rule="R-DOC-05",
            )

    return created


def run_coordinator_pipeline(conn: sqlite3.Connection, borrower_id: str, reprocess_docs: bool = False) -> dict[str, Any]:
    """Execute full Coordinator workflow: Agent A -> Agent B -> Agent C -> Agent D."""
    b_row = conn.execute("SELECT * FROM borrowers WHERE borrower_id = ?", (borrower_id,)).fetchone()
    if not b_row:
        raise ValueError(f"Borrower {borrower_id} not found")
    borrower = dict(b_row)
    coord_start = time.perf_counter()
    coord_started_at = utc_now()

    conn.execute(
        "UPDATE borrowers SET case_status = 'PROCESSING', last_processing_status = 'RUNNING', updated_at = ? WHERE borrower_id = ?",
        (coord_started_at, borrower_id),
    )

    # --- AGENT A: Document & Data Extraction ---
    t0 = time.perf_counter()
    s0 = utc_now()
    docs = rows_to_dicts(conn.execute("SELECT * FROM documents WHERE borrower_id = ?", (borrower_id,)).fetchall())
    extracted_count = 0
    doc_review_needed = False
    for d in docs:
        if reprocess_docs or d["processing_status"] in ("UPLOADED", "FAILED"):
            res = extract_document_to_db(conn, d["document_id"])
            extracted_count += res.get("transactions_extracted", 0)
            if res.get("status") in ("NEEDS_REVIEW", "UNREADABLE"):
                doc_review_needed = True
        elif d["processing_status"] in ("NEEDS_REVIEW", "UNREADABLE"):
            doc_review_needed = True

    total_txns_after_a = conn.execute(
        "SELECT COUNT(*) AS c FROM transactions WHERE borrower_id = ?", (borrower_id,)
    ).fetchone()["c"]
    _record_run(
        conn, borrower_id, "AGENT_A_EXTRACTION",
        "Parse uploaded documents, run OCR/preprocessing & multilingual normalisation",
        "NEEDS_REVIEW" if doc_review_needed else "COMPLETED",
        len(docs), total_txns_after_a, [], doc_review_needed,
        f"Processed {len(docs)} document(s); {extracted_count} newly extracted txn(s), {total_txns_after_a} total.",
        int((time.perf_counter() - t0) * 1000), s0,
    )

    # --- AGENT B: Classification & Reconciliation ---
    t1 = time.perf_counter()
    s1 = utc_now()
    txns = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE borrower_id = ?", (borrower_id,)).fetchall())
    classified_count = 0
    needs_review_count = 0
    for t in txns:
        if t["review_status"] in ("CONFIRMED", "OVERRIDDEN"):
            continue
        cls = classify_single_transaction(conn, t, borrower)
        conn.execute(
            """
            UPDATE transactions
            SET category = ?, classification_confidence = ?, classification_explanation = ?,
                seasonality_tag = ?, citation_refs_json = ?, review_status = ?, updated_at = ?
            WHERE transaction_id = ?
            """,
            (
                cls["category"], cls["confidence"], cls["explanation"],
                cls["seasonality_tag"], dumps(cls["citations"]),
                cls["review_status"], utc_now(), t["transaction_id"],
            ),
        )
        conn.execute(
            """
            INSERT INTO transaction_categories (
                cat_history_id, transaction_id, borrower_id, category, confidence,
                explanation, kb_citations_json, actor_type, actor_id, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'AGENT_B', 'AGENT_B_CLASSIFICATION', ?)
            """,
            (
                new_id("CH"), t["transaction_id"], borrower_id, cls["category"],
                cls["confidence"], cls["explanation"], dumps(cls["citations"]), utc_now(),
            ),
        )
        classified_count += 1
        if cls["review_status"] == "PENDING_REVIEW":
            needs_review_count += 1

    # Reload updated txns & run deterministic duplicate/transfer matcher
    txns_updated = rows_to_dicts(conn.execute("SELECT * FROM transactions WHERE borrower_id = ?", (borrower_id,)).fetchall())
    dups, transfers = detect_duplicates_and_transfers(txns_updated)

    existing_dup_decisions = {
        tuple(sorted((r["primary_transaction_id"], r["candidate_transaction_id"]))): r
        for r in conn.execute(
            "SELECT * FROM duplicate_matches WHERE borrower_id = ? AND officer_decision != 'PENDING'",
            (borrower_id,),
        ).fetchall()
    }
    conn.execute("DELETE FROM duplicate_matches WHERE borrower_id = ? AND officer_decision = 'PENDING'", (borrower_id,))
    new_dup_count = 0
    for dm in dups:
        pk = tuple(sorted((dm["primary_transaction_id"], dm["candidate_transaction_id"])))
        if pk in existing_dup_decisions:
            continue
        conn.execute(
            """
            INSERT INTO duplicate_matches (
                match_id, borrower_id, primary_transaction_id, candidate_transaction_id,
                match_state, match_kind, similarity_score, matching_reason,
                evidence_json, officer_decision, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
            """,
            (
                new_id("DUP"), borrower_id, dm["primary_transaction_id"], dm["candidate_transaction_id"],
                dm["match_state"], dm["match_kind"], dm["similarity_score"],
                dm["matching_reason"], dumps(dm["evidence"]), utc_now(),
            ),
        )
        # Update candidate duplicate_state without excluding weak matches automatically!
        conn.execute(
            "UPDATE transactions SET duplicate_state = ? WHERE transaction_id = ? AND is_excluded_from_totals = 0",
            (dm["match_state"], dm["candidate_transaction_id"]),
        )
        new_dup_count += 1

    conn.execute("DELETE FROM transfer_matches WHERE borrower_id = ? AND officer_decision = 'PENDING'", (borrower_id,))
    for tr in transfers:
        exists_tr = conn.execute(
            "SELECT 1 FROM transfer_matches WHERE borrower_id = ? AND source_transaction_id = ? AND officer_decision != 'PENDING'",
            (borrower_id, tr["source_transaction_id"]),
        ).fetchone()
        if exists_tr:
            continue
        conn.execute(
            """
            INSERT INTO transfer_matches (
                transfer_id, borrower_id, source_transaction_id, counter_transaction_id,
                transfer_type, confidence, reason, officer_decision, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING', ?)
            """,
            (
                new_id("TRF"), borrower_id, tr["source_transaction_id"], tr["counter_transaction_id"],
                tr["transfer_type"], tr["confidence"], tr["reason"], utc_now(),
            ),
        )

    b_review = needs_review_count > 0 or new_dup_count > 0
    _record_run(
        conn, borrower_id, "AGENT_B_CLASSIFICATION",
        "8-category classification with cited RAG rules, duplicate & transfer detection",
        "NEEDS_REVIEW" if b_review else "COMPLETED",
        len(txns_updated), classified_count + new_dup_count, ["AGENT_A_EXTRACTION"], b_review,
        f"Classified {classified_count} txn(s), flagged {new_dup_count} duplicate candidate(s) and {len(transfers)} transfer candidate(s).",
        int((time.perf_counter() - t1) * 1000), s1,
    )

    # --- AGENT C: Cash-Flow & Seasonality Analysis (Deterministic Decimal Engine) ---
    t2 = time.perf_counter()
    s2 = utc_now()
    analytics = refresh_cashflow_and_analytics(conn, borrower_id)
    cf = analytics["cashflow"]
    c_review = bool(cf["missing_months"]) or analytics["gap_count"] > 0
    _record_run(
        conn, borrower_id, "AGENT_C_CASHFLOW",
        "Deterministic Decimal cash-flow reconstruction, reconciliation, seasonality & gap checks",
        "NEEDS_REVIEW" if c_review else "COMPLETED",
        len(txns_updated), len(cf["monthly"]), ["AGENT_B_CLASSIFICATION"], c_review,
        (
            f"Reconciled {cf['reconciliation']['status']}: inflow INR {cf['totals']['total_inflow']}, "
            f"outflow INR {cf['totals']['total_outflow']}, missing months={len(cf['missing_months'])}, "
            f"gaps={analytics['gap_count']}."
        ),
        int((time.perf_counter() - t2) * 1000), s2,
    )

    # --- AGENT D: Financial Story & Officer Query Builder ---
    t3 = time.perf_counter()
    s3 = utc_now()
    q_count = generate_officer_questions(conn, borrower_id)
    _record_run(
        conn, borrower_id, "AGENT_D_STORY_QUERY",
        "Generate evidence-backed activity profile and neutral officer clarification questions",
        "NEEDS_REVIEW" if q_count > 0 else "COMPLETED",
        analytics["gap_count"] + len(txns_updated), q_count, ["AGENT_C_CASHFLOW"], q_count > 0,
        f"Built borrower activity profile and generated {q_count} officer clarification question(s).",
        int((time.perf_counter() - t3) * 1000), s3,
    )

    # Coordinator summary
    final_status = "REVIEW_REQUIRED" if (doc_review_needed or b_review or c_review or q_count > 0) else "REVIEW_REQUIRED"
    if borrower["case_status"] == "CONFIRMED":
        final_status = "CONFIRMED"

    conn.execute(
        "UPDATE borrowers SET case_status = ?, last_processing_status = 'COMPLETED', updated_at = ? WHERE borrower_id = ?",
        (final_status, utc_now(), borrower_id),
    )
    coord_run_id = _record_run(
        conn, borrower_id, "COORDINATOR",
        "Orchestrate Agents A -> B -> C -> D, verify dependencies & route exceptions for human review",
        "NEEDS_REVIEW" if (b_review or c_review) else "COMPLETED",
        4, 4, ["AGENT_A_EXTRACTION", "AGENT_B_CLASSIFICATION", "AGENT_C_CASHFLOW", "AGENT_D_STORY_QUERY"],
        True,
        f"Pipeline completed for {borrower_id}. Human officer confirmation required before finalising.",
        int((time.perf_counter() - coord_start) * 1000), coord_started_at,
    )
    log_audit(
        conn, borrower_id, "AGENT_PIPELINE_RUN", "COORDINATOR",
        f"Executed full 4-agent pipeline for {borrower_id} (reconciled={cf['reconciliation']['status']}, gaps={analytics['gap_count']}, questions={q_count}).",
        source_ref=coord_run_id,
    )

    return {
        "borrower_id": borrower_id,
        "coordinator_run_id": coord_run_id,
        "case_status": final_status,
        "reconciliation_status": cf["reconciliation"]["status"],
        "transactions_count": len(txns_updated),
        "duplicate_candidates": new_dup_count,
        "transfer_candidates": len(transfers),
        "evidence_gaps": analytics["gap_count"],
        "officer_questions": q_count,
    }
