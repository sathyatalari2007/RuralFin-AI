"""Downloadable borrower financial evidence reports (PDF, Excel, CSV).

Always includes mandatory disclaimers stating RuralFin AI is NOT a credit scoring
or lending recommendation engine. Never outputs lending verdicts.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

from app.config import REPORT_DISCLAIMER, REPORTS_DIR, SAFETY_BANNER
from app.db.database import loads, utc_now


def _collect_report_data(bundle: dict[str, Any]) -> dict[str, Any]:
    return bundle


def generate_pdf_report(bundle: dict[str, Any], out_path: Path) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    b = bundle["borrower"]
    cf = bundle["cashflow"]
    tot = cf["totals"]
    docs = bundle["documents"]
    txns = bundle["transactions"]
    dups = bundle["duplicate_matches"]
    gaps = bundle["evidence_gaps"]
    questions = bundle["officer_questions"]
    patterns = bundle["seasonal_patterns"]
    profile = bundle["business_profile"] or {}
    audits = bundle["audit_logs"][:20]

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"RuralFin AI Evidence Report - {b['borrower_id']}",
    )
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0F172A")
    blue = colors.HexColor("#1D4ED8")
    light_bg = colors.HexColor("#F1F5F9")
    amber_bg = colors.HexColor("#FEF3C7")

    h1 = ParagraphStyle("H1", parent=styles["Heading1"], textColor=navy, fontSize=16, spaceAfter=4)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], textColor=blue, fontSize=11, spaceBefore=10, spaceAfter=4)
    small = ParagraphStyle("Small", parent=styles["Normal"], fontSize=7.5, leading=10, textColor=colors.HexColor("#334155"))
    disc = ParagraphStyle("Disc", parent=styles["Normal"], fontSize=8, leading=11, textColor=colors.HexColor("#92400E"))

    story: list[Any] = []
    story.append(Paragraph("RuralFin AI — Borrower Financial Evidence Report", h1))
    story.append(Paragraph(f"<b>{SAFETY_BANNER}</b> | Generated: {utc_now()}", small))
    story.append(Spacer(1, 4))
    disc_tbl = Table([[Paragraph(f"<b>Mandatory Disclosure:</b> {REPORT_DISCLAIMER}", disc)]], colWidths=[182 * mm])
    disc_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), amber_bg),
        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#F59E0B")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(disc_tbl)

    # 1. Borrower Profile
    story.append(Paragraph("1. Borrower Profile & Review Status", h2))
    p_rows = [
        ["Borrower ID", b["borrower_id"], "Name", b["name"]],
        ["Occupation", b["occupation"], "Activity Type", b["activity_type"]],
        ["Location", f"{b['village']}, {b['district']}, {b['state']}", "Period Covered", f"{cf['period_start'] or 'N/A'} to {cf['period_end'] or 'N/A'}"],
        ["Case Status", b["case_status"], "Officer Confirmation", b.get("confirmed_by") or "PENDING CONFIRMATION"],
        ["Coverage Ratio", cf["coverage_ratio"], "Missing Months", ", ".join(cf["missing_months"]) or "None"],
    ]
    pt = Table(p_rows, colWidths=[34 * mm, 57 * mm, 36 * mm, 55 * mm])
    pt.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), light_bg),
        ("BACKGROUND", (2, 0), (2, -1), light_bg),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(pt)

    # 2. Cash-Flow Summary (Exact Decimal)
    story.append(Paragraph("2. Reconstructed Cash-Flow Summary (Deterministic Decimal Arithmetic)", h2))
    cf_rows = [
        ["Metric", "Amount (INR)", "Metric", "Amount (INR)"],
        ["Total Observed Inflow", tot["total_inflow"], "Total Observed Outflow", tot["total_outflow"]],
        ["Net Observed Movement*", tot["net_observed_movement"], "Reconciliation Status", cf["reconciliation"]["status"]],
        ["Business Revenue", tot["business_revenue"], "Agri / Livelihood Receipts", tot["agri_livelihood"]],
        ["Family / Own Transfers", tot["family_own_transfer"], "Subsidies / Benefits", tot["subsidy_benefit"]],
        ["Loans / Advances", tot["loan_advance"], "Asset Sales (One-Time)", tot["asset_sale"]],
        ["Expenses", tot["expense_total"], "UNKNOWN (Isolated)", tot["unknown_amount"]],
        ["Confirmed Excluded Duplicates", str(tot["excluded_dup_count"]), "Active Txn Count", str(tot["transaction_count"])],
    ]
    cft = Table(cf_rows, colWidths=[48 * mm, 43 * mm, 48 * mm, 43 * mm])
    cft.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
    ]))
    story.append(cft)
    story.append(Paragraph("*Net observed movement is NOT profit, surplus, or repayment capacity (KB-005@v1#R-CF-06).", small))

    # 3. Document Inventory
    story.append(Paragraph(f"3. Document Inventory ({len(docs)} documents)", h2))
    if docs:
        d_rows = [["Doc ID", "Filename", "Category", "OCR Conf", "Status", "Lang"]]
        for d in docs[:25]:
            d_rows.append([
                d["document_id"], d["original_filename"][:32], d["document_category"],
                f"{d['ocr_confidence']:.2f}" if d.get("ocr_confidence") is not None else "N/A",
                d["processing_status"], d.get("language_detected", "en"),
            ])
        dt = Table(d_rows, colWidths=[26 * mm, 64 * mm, 36 * mm, 16 * mm, 26 * mm, 14 * mm])
        dt.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 6.8),
        ]))
        story.append(dt)

    # 4. Transaction Ledger (excerpt up to 50)
    story.append(Paragraph(f"4. Classified Transactions ({len(txns)} total)", h2))
    t_rows = [["Txn ID", "Date", "Description (Original)", "INR", "Category", "Dup State"]]
    for t in txns[:50]:
        t_rows.append([
            t["transaction_id"], t.get("txn_date") or "MISSING",
            Paragraph((t["original_description"] or "")[:52], ParagraphStyle("cell", fontSize=6.2, leading=7.2)),
            t.get("amount_decimal") or "?",
            t["category"].replace("AGRICULTURE_OR_LIVELIHOOD_RECEIPT", "AGRI_LIVELIHOOD"),
            "EXCL_DUP" if t.get("is_excluded_from_totals") else t.get("duplicate_state", "UNIQUE")[:12],
        ])
    tt = Table(t_rows, colWidths=[24 * mm, 19 * mm, 66 * mm, 19 * mm, 33 * mm, 21 * mm])
    tt.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 6.2),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(tt)

    # 5. Seasonality & Business Profile
    story.append(Paragraph("5. Seasonality & Business Activity Profile", h2))
    if profile.get("narrative_summary"):
        story.append(Paragraph(profile["narrative_summary"], small))
    if patterns:
        s_rows = [["Label", "Title", "Months", "Amount (INR)"]]
        for p in patterns:
            s_rows.append([p["pattern_label"][:24], p["title"], ", ".join(p["months"][:6]), p["total_amount"]])
        st = Table(s_rows, colWidths=[44 * mm, 62 * mm, 46 * mm, 30 * mm])
        st.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), blue),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 6.8),
        ]))
        story.append(Spacer(1, 3))
        story.append(st)

    # 6. Duplicate Reconciliation & Evidence Gaps
    story.append(Paragraph(f"6. Duplicate Reconciliation ({len(dups)}) & Evidence Gaps ({len(gaps)})", h2))
    if dups:
        dm_rows = [["Pair", "State", "Score", "Decision"]]
        for d in dups[:15]:
            dm_rows.append([
                f"{d['primary_transaction_id']} / {d['candidate_transaction_id']}",
                d["match_state"], str(d["similarity_score"]), d["officer_decision"],
            ])
        dmt = Table(dm_rows, colWidths=[66 * mm, 48 * mm, 18 * mm, 50 * mm])
        dmt.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.35, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 6.8),
        ]))
        story.append(dmt)
        story.append(Spacer(1, 3))
    for g in gaps[:12]:
        story.append(Paragraph(f"• [{g['severity']}] <b>{g['gap_type']}</b>: {g['description']}", small))

    # 7. Officer Questions
    story.append(Paragraph(f"7. Officer Clarification Questions ({len(questions)})", h2))
    for q in questions[:12]:
        story.append(Paragraph(f"• [{q['priority']}] {q['question_text']} <i>({q.get('related_transaction_id') or q.get('source_ref') or 'case-level'})</i>", small))

    # 8. Recent Audit Reference
    story.append(Paragraph("8. Audit Trail Reference (No Private Chain-of-Thought Stored)", h2))
    for a in audits[:10]:
        story.append(Paragraph(f"• {a['created_at']} | <b>{a['actor']}</b> | {a['action_summary']}", small))

    doc.build(story)
    return out_path


def generate_excel_report(bundle: dict[str, Any], out_path: Path) -> Path:
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    # Summary sheet
    ws = wb.active
    ws.title = "Summary"
    b = bundle["borrower"]
    cf = bundle["cashflow"]
    tot = cf["totals"]
    ws.append(["RuralFin AI — Borrower Financial Evidence Report"])
    ws.append([SAFETY_BANNER])
    ws.append(["Disclosure", REPORT_DISCLAIMER])
    ws.append([])
    for k, v in [
        ("Borrower ID", b["borrower_id"]),
        ("Borrower Name", b["name"]),
        ("Occupation", b["occupation"]),
        ("Activity Type", b["activity_type"]),
        ("Case Status", b["case_status"]),
        ("Officer Confirmed By", b.get("confirmed_by") or "PENDING"),
        ("Period Coverage", cf["coverage_ratio"]),
        ("Missing Months", ", ".join(cf["missing_months"]) or "None"),
        ("Reconciliation Status", cf["reconciliation"]["status"]),
        ("Total Inflow (INR)", tot["total_inflow"]),
        ("Total Outflow (INR)", tot["total_outflow"]),
        ("Net Observed Movement (INR)", tot["net_observed_movement"]),
        ("Business Revenue (INR)", tot["business_revenue"]),
        ("Agri / Livelihood (INR)", tot["agri_livelihood"]),
        ("Family / Own Transfer (INR)", tot["family_own_transfer"]),
        ("Subsidy / Benefit (INR)", tot["subsidy_benefit"]),
        ("Loan / Advance (INR)", tot["loan_advance"]),
        ("Asset Sale (INR)", tot["asset_sale"]),
        ("Expense Total (INR)", tot["expense_total"]),
        ("UNKNOWN Isolated (INR)", tot["unknown_amount"]),
        ("Excluded Confirmed Duplicates", tot["excluded_dup_count"]),
    ]:
        ws.append([k, v])

    def _add_sheet(title: str, headers: list[str], rows: list[list[Any]]) -> None:
        s = wb.create_sheet(title)
        s.append(headers)
        for col_idx in range(1, len(headers) + 1):
            c = s.cell(row=1, column=col_idx)
            c.fill = header_fill
            c.font = header_font
        for r in rows:
            s.append(r)

    _add_sheet(
        "Transactions",
        ["Txn ID", "Doc ID", "Date", "Original Desc", "Normalised Desc", "Lang", "Amount (INR)", "Direction", "Category", "Confidence", "Seasonality", "Dup State", "Excluded", "Explanation"],
        [
            [
                t["transaction_id"], t.get("document_id"), t.get("txn_date"),
                t["original_description"], t.get("normalised_description"), t.get("detected_language"),
                t.get("amount_decimal"), t["direction"], t["category"],
                t.get("classification_confidence"), t.get("seasonality_tag"),
                t.get("duplicate_state"), bool(t.get("is_excluded_from_totals")),
                t.get("classification_explanation"),
            ]
            for t in bundle["transactions"]
        ],
    )
    _add_sheet(
        "Monthly Cashflow",
        ["Month", "Missing", "Inflow", "Outflow", "Net Observed", "Business Rev", "Agri/Livelihood", "Family/Own", "Subsidy", "Loan/Advance", "Asset Sale", "Expense", "Unknown", "Txn Count", "Excl Dups"],
        [
            [
                m["month_key"], m["is_missing_month"], m["total_inflow"], m["total_outflow"],
                m["net_observed_movement"], m["business_revenue"], m["agri_livelihood"],
                m["family_own_transfer"], m["subsidy_benefit"], m["loan_advance"],
                m["asset_sale"], m["expense_total"], m["unknown_amount"],
                m["transaction_count"], m["excluded_dup_count"],
            ]
            for m in cf["monthly"]
        ],
    )
    _add_sheet(
        "Duplicates",
        ["Match ID", "Primary Txn", "Candidate Txn", "State", "Score", "Decision", "Reason"],
        [
            [d["match_id"], d["primary_transaction_id"], d["candidate_transaction_id"], d["match_state"], d["similarity_score"], d["officer_decision"], d["matching_reason"]]
            for d in bundle["duplicate_matches"]
        ],
    )
    _add_sheet(
        "Evidence Gaps",
        ["Gap ID", "Type", "Severity", "Month", "Doc ID", "Txn ID", "Status", "Description"],
        [
            [g["gap_id"], g["gap_type"], g["severity"], g.get("month_key"), g.get("document_id"), g.get("transaction_id"), g["review_status"], g["description"]]
            for g in bundle["evidence_gaps"]
        ],
    )
    _add_sheet(
        "Officer Questions",
        ["Question ID", "Priority", "Topic", "Question", "Source Txn", "Status"],
        [
            [q["question_id"], q["priority"], q["topic"], q["question_text"], q.get("related_transaction_id"), q["resolution_status"]]
            for q in bundle["officer_questions"]
        ],
    )
    _add_sheet(
        "Audit Trail",
        ["Audit ID", "Timestamp", "Actor", "Event Type", "Summary"],
        [[a["audit_id"], a["created_at"], a["actor"], a["event_type"], a["action_summary"]] for a in bundle["audit_logs"]],
    )

    wb.save(str(out_path))
    return out_path


def generate_csv_report(bundle: dict[str, Any], out_path: Path) -> Path:
    b = bundle["borrower"]
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([f"# RuralFin AI Evidence Report — {SAFETY_BANNER}"])
        w.writerow([f"# {REPORT_DISCLAIMER}"])
        w.writerow([f"# Borrower: {b['borrower_id']} ({b['name']}) | Status: {b['case_status']}"])
        w.writerow([
            "transaction_id", "borrower_id", "document_id", "txn_date", "month_key",
            "original_description", "normalised_description", "detected_language",
            "amount_inr", "direction", "category", "classification_confidence",
            "seasonality_tag", "reference_id", "duplicate_state", "excluded_from_totals",
            "review_status", "explanation",
        ])
        for t in bundle["transactions"]:
            w.writerow([
                t["transaction_id"], t["borrower_id"], t.get("document_id"),
                t.get("txn_date"), t.get("month_key"), t["original_description"],
                t.get("normalised_description"), t.get("detected_language"),
                t.get("amount_decimal"), t["direction"], t["category"],
                t.get("classification_confidence"), t.get("seasonality_tag"),
                t.get("reference_id"), t.get("duplicate_state"),
                bool(t.get("is_excluded_from_totals")), t.get("review_status"),
                t.get("classification_explanation"),
            ])
    return out_path
