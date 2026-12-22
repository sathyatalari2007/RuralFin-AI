"""Deterministic evidence quality & gap analysis."""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.tools.arithmetic import to_dec

LARGE_RECEIPT_THRESHOLD = Decimal("20000.00")


def detect_evidence_gaps(
    borrower: dict[str, Any],
    documents: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    duplicate_matches: list[dict[str, Any]],
    cashflow: dict[str, Any],
) -> list[dict[str, Any]]:
    gaps: list[dict[str, Any]] = []

    # 1. Missing months in declared period
    for mk in cashflow.get("missing_months", []):
        gaps.append({
            "gap_type": "MISSING_MONTH",
            "severity": "HIGH",
            "description": f"No financial records or transactions found for month {mk} within the borrower's review period.",
            "suggested_clarification": f"Can you provide passbook, cashbook, or UPI records covering {mk}?",
            "document_id": None,
            "transaction_id": None,
            "month_key": mk,
        })

    # 2. Unreadable / low-confidence documents
    for doc in documents:
        if doc.get("processing_status") == "UNREADABLE":
            gaps.append({
                "gap_type": "UNREADABLE_PAGE",
                "severity": "HIGH",
                "description": f"Document '{doc['original_filename']}' could not be read reliably via OCR.",
                "suggested_clarification": "Request a clearer scan/photo or verify entries manually against the original.",
                "document_id": doc["document_id"],
                "transaction_id": None,
                "month_key": None,
            })
        elif doc.get("ocr_confidence") is not None and float(doc["ocr_confidence"]) < 0.7:
            gaps.append({
                "gap_type": "LOW_CONFIDENCE_OCR",
                "severity": "MEDIUM",
                "description": (
                    f"Document '{doc['original_filename']}' has low OCR confidence "
                    f"({float(doc['ocr_confidence']):.2f}). Manual verification advised."
                ),
                "suggested_clarification": "Compare extracted values side by side with the original image/scan.",
                "document_id": doc["document_id"],
                "transaction_id": None,
                "month_key": None,
            })

    # 3. Transaction-level gaps
    for txn in transactions:
        amt = to_dec(txn.get("amount_decimal"))
        if not txn.get("txn_date"):
            gaps.append({
                "gap_type": "INCOMPLETE_TRANSACTION",
                "severity": "MEDIUM",
                "description": f"Transaction {txn['transaction_id']} is missing a valid date (raw: '{txn.get('raw_date_text', '')}').",
                "suggested_clarification": f"Please confirm the date for entry '{txn.get('original_description', '')[:80]}'.",
                "document_id": txn.get("document_id"),
                "transaction_id": txn["transaction_id"],
                "month_key": None,
            })
        if txn.get("amount_decimal") is None:
            gaps.append({
                "gap_type": "INCOMPLETE_TRANSACTION",
                "severity": "HIGH",
                "description": f"Transaction {txn['transaction_id']} has an unreadable or missing amount (raw: '{txn.get('raw_amount_text', '')}').",
                "suggested_clarification": "Please verify the exact INR amount from the original source document.",
                "document_id": txn.get("document_id"),
                "transaction_id": txn["transaction_id"],
                "month_key": txn.get("month_key"),
            })
        if txn.get("category") == "UNKNOWN":
            sev = "HIGH" if amt >= LARGE_RECEIPT_THRESHOLD else "MEDIUM"
            gtype = "UNEXPLAINED_CASH_DEPOSIT" if amt >= LARGE_RECEIPT_THRESHOLD else "UNKNOWN_PURPOSE"
            gaps.append({
                "gap_type": gtype,
                "severity": sev,
                "description": (
                    f"Transaction {txn['transaction_id']} (INR {amt}) has no clear purpose: "
                    f"'{txn.get('original_description', '')[:100]}'."
                ),
                "suggested_clarification": f"What is the source and purpose of the INR {amt} entry on {txn.get('txn_date') or 'unspecified date'}?",
                "document_id": txn.get("document_id"),
                "transaction_id": txn["transaction_id"],
                "month_key": txn.get("month_key"),
            })
        elif txn.get("is_handwritten") and float(txn.get("extraction_confidence", 1.0)) < 0.72:
            gaps.append({
                "gap_type": "LOW_CONFIDENCE_OCR",
                "severity": "MEDIUM",
                "description": f"Handwritten entry {txn['transaction_id']} has uncertain OCR extraction.",
                "suggested_clarification": "Verify handwritten note text and amount with the applicant.",
                "document_id": txn.get("document_id"),
                "transaction_id": txn["transaction_id"],
                "month_key": txn.get("month_key"),
            })

    # 4. Duplicate & conflicting record gaps
    for dm in duplicate_matches:
        if dm.get("officer_decision") in ("CONFIRMED_DUPLICATE", "SEPARATE_TRANSACTIONS", "REJECTED_MATCH"):
            continue
        is_conflict = dm.get("match_kind") == "REPEATED_UPI_REF" and dm.get("evidence", {}).get("amount_equal") is False
        gaps.append({
            "gap_type": "CONFLICTING_AMOUNTS" if is_conflict else "POSSIBLE_DUPLICATE",
            "severity": "HIGH" if (is_conflict or dm["match_state"] == "EXACT_DUPLICATE") else "MEDIUM",
            "description": dm["matching_reason"],
            "suggested_clarification": "Compare both source entries and confirm whether they are the same transaction or distinct.",
            "document_id": None,
            "transaction_id": dm["candidate_transaction_id"],
            "month_key": None,
        })

    # 5. Unsupported declarations
    has_agri = any(t.get("category") == "AGRICULTURE_OR_LIVELIHOOD_RECEIPT" for t in transactions)
    has_dairy = any(t.get("seasonality_tag") == "RECURRING_DAIRY" for t in transactions)
    has_biz = any(t.get("category") == "BUSINESS_REVENUE" for t in transactions)

    if borrower.get("dairy_activity") and not has_dairy:
        gaps.append({
            "gap_type": "UNSUPPORTED_DECLARATION",
            "severity": "MEDIUM",
            "description": f"Declared dairy activity ('{borrower['dairy_activity']}') has no supporting dairy/milk receipt evidence.",
            "suggested_clarification": "Request dairy cooperative slips, milk collection register, or UPI settlement records.",
            "document_id": None,
            "transaction_id": None,
            "month_key": None,
        })
    if borrower.get("agriculture_activity") and not has_agri:
        gaps.append({
            "gap_type": "UNSUPPORTED_DECLARATION",
            "severity": "MEDIUM",
            "description": f"Declared agricultural activity ('{borrower['agriculture_activity']}') lacks supporting crop/mandi receipts.",
            "suggested_clarification": "Request mandi sale slips, buyer receipts, or harvest cashbook records.",
            "document_id": None,
            "transaction_id": None,
            "month_key": None,
        })
    if not documents:
        gaps.append({
            "gap_type": "MISSING_DOCUMENTS",
            "severity": "HIGH",
            "description": "No supporting financial documents have been uploaded for this borrower.",
            "suggested_clarification": "Upload bank statements, passbooks, UPI summaries, cashbooks, or receipts.",
            "document_id": None,
            "transaction_id": None,
            "month_key": None,
        })
    elif borrower.get("activity_type", "").lower() in ("retail", "trading", "tailoring", "transport", "repair", "vendor") and not has_biz:
        gaps.append({
            "gap_type": "UNSUPPORTED_DECLARATION",
            "severity": "MEDIUM",
            "description": f"Declared business activity ('{borrower.get('activity_type')}') has no classified BUSINESS_REVENUE entries yet.",
            "suggested_clarification": "Upload shop sales register, invoices, or business UPI summary.",
            "document_id": None,
            "transaction_id": None,
            "month_key": None,
        })

    return gaps
