"""Idempotent synthetic dataset generator & database seeder for RuralFin AI.

Creates 10 fictional borrower profiles (~120+ realistic transactions across 6-12 months)
with REAL multi-format documents written to data/synthetic_docs/:
  - PDF bank statements (ReportLab)
  - PNG cashbook & handwritten-style notes (Pillow + PNG text metadata)
  - CSV UPI summaries
  - TXT Telugu / Romanised Telugu notes
  - XLSX ledger sheets
  - DOCX business invoices

Centerpiece demo borrower: BR-001 Ramesh Kumar (Dairy & Agriculture Twist Case).
ALL DATA IS 100% FICTIONAL / SYNTHETIC.
"""
from __future__ import annotations

import csv
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from app.agents.coordinator import run_coordinator_pipeline
from app.config import SYNTHETIC_DOCS_DIR, UPLOADS_DIR
from app.db.database import dumps, log_audit, new_id, utc_now
from app.rag.kb_engine import index_kb_directory


def _write_csv(path: Path, rows: list[dict[str, str]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = ["date", "description", "amount", "direction", "reference_id", "account", "counterparty", "handwritten"]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=headers)
        w.writeheader()
        for r in rows:
            w.writerow({h: r.get(h, "") for h in headers})
    return path


def _write_pdf_statement(path: Path, title: str, borrower_name: str, acct_mask: str, lines: list[str]) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    y = h - 42
    c.setFont("Helvetica-Bold", 13)
    c.drawString(40, y, f"SIMULATED COOPERATIVE URBAN BANK (AP) — {title}")
    y -= 18
    c.setFont("Helvetica", 9)
    c.drawString(40, y, f"Borrower: {borrower_name} | Account: {acct_mask} | FICTIONAL SYNTHETIC RECORD")
    y -= 20
    c.line(40, y, w - 40, y)
    y -= 16
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(40, y, "DATE | DESCRIPTION | AMOUNT | DIRECTION | REF")
    y -= 14
    c.setFont("Helvetica", 8)
    for ln in lines:
        if y < 50:
            c.showPage()
            y = h - 45
            c.setFont("Helvetica", 8)
        c.drawString(40, y, ln[:108])
        y -= 13
    c.save()
    return path


def _write_image_note(path: Path, heading: str, lines: list[str], handwritten: bool = False) -> Path:
    """Create a realistic synthetic cashbook/handwritten scan PNG carrying embedded text metadata."""
    from PIL import Image, ImageDraw, ImageFont, PngImagePlugin

    path.parent.mkdir(parents=True, exist_ok=True)
    bg = (250, 244, 224) if handwritten else (246, 248, 252)
    img = Image.new("RGB", (920, max(320, 120 + len(lines) * 44)), bg)
    draw = ImageDraw.Draw(img)

    # Notebook lines
    for ly in range(84, img.height - 20, 44):
        draw.line((28, ly, img.width - 28, ly), fill=(210, 220, 232), width=1)
    if handwritten:
        draw.line((80, 0, 80, img.height), fill=(224, 150, 150), width=2)

    try:
        font_h = ImageFont.truetype("arial.ttf", 20)
        font_b = ImageFont.truetype("arial.ttf", 16)
    except Exception:
        font_h = ImageFont.load_default()
        font_b = ImageFont.load_default()

    draw.text((94 if handwritten else 36, 28), f"{heading} [SYNTHETIC]", fill=(20, 34, 64), font=font_h)
    y = 94
    for ln in lines:
        # Mask non-ASCII glyphs visually if default font lacks Telugu script, metadata holds exact UTF-8
        display_ln = "".join(ch if ord(ch) < 128 else "?" for ch in ln) if font_b == ImageFont.load_default() else ln
        draw.text((94 if handwritten else 36, y), display_ln[:95], fill=(35, 45, 78) if handwritten else (15, 23, 42), font=font_b)
        y += 44

    meta = PngImagePlugin.PngInfo()
    meta.add_text("ruralfin_ocr_text", "\n".join(lines))
    img.save(str(path), format="PNG", pnginfo=meta)
    return path


def _write_xlsx(path: Path, rows: list[dict[str, str]]) -> Path:
    import openpyxl

    path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Ledger"
    headers = ["date", "description", "amount", "direction", "reference_id", "counterparty"]
    ws.append(headers)
    for r in rows:
        ws.append([r.get(h, "") for h in headers])
    wb.save(str(path))
    return path


def _write_docx(path: Path, title: str, rows: list[dict[str, str]]) -> Path:
    from docx import Document

    path.parent.mkdir(parents=True, exist_ok=True)
    d = Document()
    d.add_heading(f"{title} (FICTIONAL SYNTHETIC RECORD)", level=1)
    d.add_paragraph("Simulated document for RuralFin AI evidence analysis.")
    tbl = d.add_table(rows=1, cols=5)
    for i, h in enumerate(["date", "description", "amount", "direction", "reference_id"]):
        tbl.rows[0].cells[i].text = h
    for r in rows:
        cells = tbl.add_row().cells
        for i, h in enumerate(["date", "description", "amount", "direction", "reference_id"]):
            cells[i].text = str(r.get(h, ""))
    d.save(str(path))
    return path


def _write_txt(path: Path, lines: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _register_doc(
    conn: sqlite3.Connection,
    borrower_id: str,
    file_path: Path,
    doc_category: str = "unknown_document",
) -> str:
    dest_dir = UPLOADS_DIR / borrower_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / file_path.name
    shutil.copy2(file_path, dest)
    doc_id = new_id("DOC")
    now = utc_now()
    ext = file_path.suffix.lower()
    mime_map = {
        ".pdf": "application/pdf", ".csv": "text/csv", ".png": "image/png",
        ".jpg": "image/jpeg", ".txt": "text/plain",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    conn.execute(
        """
        INSERT INTO documents (
            document_id, borrower_id, original_filename, stored_path, file_ext,
            mime_type, file_size_bytes, document_category, processing_status,
            source_metadata_json, uploaded_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'UPLOADED', ?, ?)
        """,
        (
            doc_id, borrower_id, file_path.name, str(dest), ext,
            mime_map.get(ext, "application/octet-stream"), dest.stat().st_size,
            doc_category, dumps({"synthetic": True}), now,
        ),
    )
    return doc_id


def _insert_borrower(conn: sqlite3.Connection, b: dict[str, Any]) -> None:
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
            b["borrower_id"], b["name"], b["contact"], b["village"], b["district"],
            "Andhra Pradesh", b["occupation"], b["activity_type"],
            b.get("agri", ""), b.get("dairy", ""), b.get("op_period", "4 years"),
            dumps(b.get("declared", [])), b["start"], b["end"],
            b.get("declared_inflow"), b.get("remarks", ""), now, now,
        ),
    )


def seed_database(conn: sqlite3.Connection, force: bool = False) -> dict[str, Any]:
    """Idempotently index KB and populate 10 synthetic borrowers (incl. BR-001 Ramesh Kumar)."""
    kb_count = index_kb_directory(conn)

    existing = conn.execute("SELECT COUNT(*) AS c FROM borrowers").fetchone()["c"]
    if existing > 0 and not force:
        return {"seeded": False, "kb_docs_indexed": kb_count, "borrowers": existing}

    # --- 1. BR-001 Ramesh Kumar (CENTERPIECE DEMONSTRATION SCENARIO) ---
    b1 = {
        "borrower_id": "BR-001",
        "name": "Ramesh Kumar",
        "contact": "XXXXXX4821",
        "village": "Tadepalli (Fictional)",
        "district": "Guntur",
        "occupation": "Dairy and Agriculture",
        "activity_type": "Dairy & Farming",
        "agri": "Paddy cultivation (4 acres)",
        "dairy": "3 milch buffaloes, daily society supply",
        "op_period": "6 years",
        "declared": ["Regular milk sales", "Kharif paddy harvest sales"],
        "start": "2026-01-01",
        "end": "2026-08-31",
        "declared_inflow": "26000.00",
        "remarks": "Demo twist profile: recurring milk payments, harvest spike, subsidy, family transfer, tractor sale, fertiliser expense, UPI/cashbook duplicate milk payment, and one unclear handwritten note. Month 2026-04 intentionally missing.",
    }
    _insert_borrower(conn, b1)
    d1 = SYNTHETIC_DOCS_DIR / "BR-001"
    _register_doc(conn, "BR-001", _write_csv(d1 / "br001_upi_summary.csv", [
        {"date": "2026-01-10", "description": "Sangam Dairy milk collection settlement", "amount": "14200.00", "direction": "INFLOW", "reference_id": "UPI2026011001", "account": "ramesh.dairy@ybl", "counterparty": "Sangam Dairy Coop"},
        {"date": "2026-02-10", "description": "Sangam Dairy milk collection settlement", "amount": "13800.00", "direction": "INFLOW", "reference_id": "UPI2026021002", "account": "ramesh.dairy@ybl", "counterparty": "Sangam Dairy Coop"},
        {"date": "2026-03-11", "description": "Sangam Dairy milk sales payment", "amount": "14500.00", "direction": "INFLOW", "reference_id": "UPI2026031103", "account": "ramesh.dairy@ybl", "counterparty": "Sangam Dairy Coop"},
        {"date": "2026-05-10", "description": "పాలు అమ్మిన డబ్బులు - dairy payment", "amount": "15100.00", "direction": "INFLOW", "reference_id": "UPI2026051005", "account": "ramesh.dairy@ybl", "counterparty": "Sangam Dairy Coop"},
        {"date": "2026-06-12", "description": "Sangam Dairy milk collection payment", "amount": "14900.00", "direction": "INFLOW", "reference_id": "UPI2026061206", "account": "ramesh.dairy@ybl", "counterparty": "Sangam Dairy Coop"},
        {"date": "2026-07-10", "description": "Sangam Dairy milk sales payment", "amount": "15300.00", "direction": "INFLOW", "reference_id": "UPI2026071007", "account": "ramesh.dairy@ybl", "counterparty": "Sangam Dairy Coop"},
        {"date": "2026-08-12", "description": "Palu ammina dabbulu - Aug milk bill", "amount": "15600.00", "direction": "INFLOW", "reference_id": "UPI2026081208", "account": "ramesh.dairy@ybl", "counterparty": "Sangam Dairy Coop"},
    ]), "upi_summary")

    _register_doc(conn, "BR-001", _write_pdf_statement(
        d1 / "br001_bank_statement.pdf",
        "Bank Statement", "Ramesh Kumar", "XXXX-XXXX-4821",
        [
            "2026-01-18 | Cattle feed pashuvula meta | 4200.00 | OUTFLOW | UTR:BANK0118",
            "2026-02-15 | Diesel pump and field fuel | 2800.00 | OUTFLOW | UTR:BANK0215",
            "2026-03-20 | Eravulu konnanu fertiliser shop | 6500.00 | OUTFLOW | UTR:BANK0320",
            "2026-05-18 | Panta dabbulu paddy harvest sale mandi | 92000.00 | INFLOW | UTR:MANDI0518",
            "2026-05-21 | Rythu Bharosa govt subsidy DBT | 6000.00 | INFLOW | UTR:DBT0521",
            "2026-05-22 | Amma pampindi family support | 15000.00 | INFLOW | UTR:FAM0522",
            "2026-05-26 | Tractor ammakam old tractor sale | 185000.00 | INFLOW | UTR:AST0526",
            "2026-06-20 | Seeds purchase vittanalu | 4900.00 | OUTFLOW | UTR:BANK0620",
            "2026-07-19 | Cattle feed and veterinary | 4600.00 | OUTFLOW | UTR:BANK0719",
            "2026-08-22 | Self transfer own account savings | 20000.00 | INFLOW | UTR:SELF0822",
            "2026-08-25 | SHG cooperative loan disbursement | 35000.00 | INFLOW | UTR:LOAN0825",
        ],
    ), "bank_statement")

    # Cashbook PNG image with DUPLICATE milk payment (2026-05-10 INR 15100 matching UPI summary!)
    _register_doc(conn, "BR-001", _write_image_note(
        d1 / "br001_cashbook_may.png",
        "Cashbook Page - May 2026",
        [
            "2026-05-10 | Palu ammina dabbulu dairy payment | 15100.00 | INFLOW | UPI2026051005",
            "2026-05-14 | ఎరువులు కొన్నాను fertiliser | 3400.00 | OUTFLOW | CB0514",
            "2026-05-28 | Labour kuli dabbulu weeding | 5200.00 | OUTFLOW | CB0528",
        ],
        handwritten=False,
    ), "cashbook")

    # Handwritten note PNG with UNCLEAR / NO PURPOSE transaction
    _register_doc(conn, "BR-001", _write_image_note(
        d1 / "br001_handwritten_note.png",
        "Handwritten Scrap Note",
        [
            "2026-05-29 | Dabbulu vachayi unclear no note | 18500.00 | INFLOW | HW0529",
        ],
        handwritten=True,
    ), "handwritten_note")

    # --- 2. BR-002 Lakshmi Devi (Grocery Shop Owner) ---
    _insert_borrower(conn, {
        "borrower_id": "BR-002", "name": "Lakshmi Devi", "contact": "XXXXXX2190",
        "village": "Mangalagiri (Fictional)", "district": "Guntur",
        "occupation": "Grocery Shop Owner", "activity_type": "Retail",
        "op_period": "5 years", "declared": ["Daily kirana retail sales"],
        "start": "2026-01-01", "end": "2026-06-30", "declared_inflow": "42000.00",
    })
    d2 = SYNTHETIC_DOCS_DIR / "BR-002"
    _register_doc(conn, "BR-002", _write_csv(d2 / "br002_kirana_sales.csv", [
        {"date": "2026-01-15", "description": "Kirana sales Jan counter UPI", "amount": "41200.00", "direction": "INFLOW", "reference_id": "UPIK01", "counterparty": "Retail Customers"},
        {"date": "2026-01-20", "description": "Wholesale stock purchase rice oil", "amount": "28500.00", "direction": "OUTFLOW", "reference_id": "INV901", "counterparty": "Sri Balaji Traders"},
        {"date": "2026-02-14", "description": "Kirana sales Feb daily receipts", "amount": "39800.00", "direction": "INFLOW", "reference_id": "UPIK02", "counterparty": "Retail Customers"},
        {"date": "2026-02-19", "description": "Shop rent payment", "amount": "6000.00", "direction": "OUTFLOW", "reference_id": "RNT02", "counterparty": "Landlord"},
        {"date": "2026-03-16", "description": "Kirana sales March receipts", "amount": "43600.00", "direction": "INFLOW", "reference_id": "UPIK03", "counterparty": "Retail Customers"},
        {"date": "2026-03-22", "description": "Wholesale inventory purchase", "amount": "30100.00", "direction": "OUTFLOW", "reference_id": "INV903", "counterparty": "Sri Balaji Traders"},
        {"date": "2026-04-15", "description": "Shop sales April UPI summary", "amount": "44100.00", "direction": "INFLOW", "reference_id": "UPIK04", "counterparty": "Retail Customers"},
        {"date": "2026-05-15", "description": "Kirana sales May counter", "amount": "42900.00", "direction": "INFLOW", "reference_id": "UPIK05", "counterparty": "Retail Customers"},
        {"date": "2026-05-20", "description": "Electricity bill shop", "amount": "2150.00", "direction": "OUTFLOW", "reference_id": "ELE05", "counterparty": "APSPDCL"},
        {"date": "2026-06-15", "description": "Kirana sales June counter", "amount": "45000.00", "direction": "INFLOW", "reference_id": "UPIK06", "counterparty": "Retail Customers"},
        {"date": "2026-06-18", "description": "Wholesale inventory stock purchase", "amount": "29400.00", "direction": "OUTFLOW", "reference_id": "INV906", "counterparty": "Sri Balaji Traders"},
    ]), "upi_summary")

    # --- 3. BR-003 Srinivasa Rao (Agricultural Farmer) ---
    _insert_borrower(conn, {
        "borrower_id": "BR-003", "name": "Srinivasa Rao", "contact": "XXXXXX3341",
        "village": "Tenali (Fictional)", "district": "Guntur",
        "occupation": "Agricultural Farmer", "activity_type": "Agriculture",
        "agri": "Chilli and paddy cultivation (6 acres)",
        "start": "2026-01-01", "end": "2026-06-30", "declared_inflow": "35000.00",
    })
    d3 = SYNTHETIC_DOCS_DIR / "BR-003"
    _register_doc(conn, "BR-003", _write_xlsx(d3 / "br003_farm_ledger.xlsx", [
        {"date": "2026-01-12", "description": "Seeds purchase vittanalu chilli", "amount": "12500.00", "direction": "OUTFLOW", "reference_id": "SEED01", "counterparty": "Rythu Kendra"},
        {"date": "2026-02-08", "description": "Fertiliser eravulu konnanu", "amount": "9400.00", "direction": "OUTFLOW", "reference_id": "FERT02", "counterparty": "Agri Input Store"},
        {"date": "2026-03-19", "description": "Mirchi sale harvest mandi settlement", "amount": "148000.00", "direction": "INFLOW", "reference_id": "MND0319", "counterparty": "Guntur Mirchi Yard"},
        {"date": "2026-04-04", "description": "PM-KISAN govt subsidy DBT", "amount": "2000.00", "direction": "INFLOW", "reference_id": "DBT0404", "counterparty": "Govt DBT"},
        {"date": "2026-05-12", "description": "Crop loan disbursement cooperative", "amount": "60000.00", "direction": "INFLOW", "reference_id": "CL0512", "counterparty": "PACS Coop"},
        {"date": "2026-06-11", "description": "Paddy dhanyam ammakam rice mill", "amount": "76000.00", "direction": "INFLOW", "reference_id": "RM0611", "counterparty": "Lakshmi Rice Mill"},
    ]), "agricultural_receipt")

    # --- 4. BR-004 Padmavathi M (Tailoring Business — festival season spike) ---
    _insert_borrower(conn, {
        "borrower_id": "BR-004", "name": "Padmavathi M", "contact": "XXXXXX5508",
        "village": "Bapatla (Fictional)", "district": "Bapatla",
        "occupation": "Tailoring Business", "activity_type": "Tailoring",
        "start": "2026-01-01", "end": "2026-06-30", "declared_inflow": "22000.00",
    })
    d4 = SYNTHETIC_DOCS_DIR / "BR-004"
    _register_doc(conn, "BR-004", _write_docx(d4 / "br004_tailoring_invoices.docx", "Tailoring Invoice Summary", [
        {"date": "2026-01-14", "description": "Sankranti festival sales blouse stitching", "amount": "34500.00", "direction": "INFLOW", "reference_id": "TL0114"},
        {"date": "2026-02-18", "description": "Tailoring customer payment", "amount": "18200.00", "direction": "INFLOW", "reference_id": "TL0218"},
        {"date": "2026-02-21", "description": "Cloth purchase and thread stock", "amount": "6400.00", "direction": "OUTFLOW", "reference_id": "CL0221"},
        {"date": "2026-03-19", "description": "Tailoring orders regular", "amount": "19500.00", "direction": "INFLOW", "reference_id": "TL0319"},
        {"date": "2026-04-16", "description": "Blouse stitching receipts", "amount": "17900.00", "direction": "INFLOW", "reference_id": "TL0416"},
        {"date": "2026-05-20", "description": "Tailoring orders wedding season", "amount": "28400.00", "direction": "INFLOW", "reference_id": "TL0520"},
        {"date": "2026-06-14", "description": "Sold old sewing machine asset sale", "amount": "9000.00", "direction": "INFLOW", "reference_id": "AST0614"},
    ]), "invoice")

    # --- 5. BR-005 Venkataiah K (Vegetable Vendor — missing months) ---
    _insert_borrower(conn, {
        "borrower_id": "BR-005", "name": "Venkataiah K", "contact": "XXXXXX6712",
        "village": "Ongole (Fictional)", "district": "Prakasam",
        "occupation": "Vegetable Vendor", "activity_type": "Vendor",
        "start": "2026-01-01", "end": "2026-06-30", "declared_inflow": "18000.00",
    })
    d5 = SYNTHETIC_DOCS_DIR / "BR-005"
    _register_doc(conn, "BR-005", _write_txt(d5 / "br005_veg_notes.txt", [
        "2026-01-20 | Kooragayalu ammakam vegetable sales | 16400.00 | INFLOW | REF:VG01",
        "2026-01-22 | Wholesale purchase market yard | 9800.00 | OUTFLOW | REF:VGEX01",
        "2026-02-20 | Vegetable sales Rythu Bazaar | 17200.00 | INFLOW | REF:VG02",
        "2026-05-18 | Vegetable sales May cashbook | 18900.00 | INFLOW | REF:VG05",
        "2026-06-19 | Cash deposit no note unclear | 12000.00 | INFLOW | REF:VG06U",
    ]), "cashbook")

    # --- 6. BR-006 Suresh Babu (Transport Operator) ---
    _insert_borrower(conn, {
        "borrower_id": "BR-006", "name": "Suresh Babu", "contact": "XXXXXX7822",
        "village": "Vijayawada (Fictional)", "district": "NTR",
        "occupation": "Transport Operator", "activity_type": "Transport",
        "start": "2026-01-01", "end": "2026-06-30", "declared_inflow": "32000.00",
    })
    d6 = SYNTHETIC_DOCS_DIR / "BR-006"
    _register_doc(conn, "BR-006", _write_csv(d6 / "br006_trip_log.csv", [
        {"date": "2026-01-25", "description": "Transport freight auto fare", "amount": "31500.00", "direction": "INFLOW", "reference_id": "TR01", "counterparty": "Local Traders"},
        {"date": "2026-01-27", "description": "Diesel fuel expense", "amount": "9200.00", "direction": "OUTFLOW", "reference_id": "DL01", "counterparty": "HP Fuel"},
        {"date": "2026-02-24", "description": "Transport freight trips", "amount": "29800.00", "direction": "INFLOW", "reference_id": "TR02", "counterparty": "Local Traders"},
        {"date": "2026-03-26", "description": "Auto fare monthly receipts", "amount": "33400.00", "direction": "INFLOW", "reference_id": "TR03", "counterparty": "Local Traders"},
        {"date": "2026-04-25", "description": "Transport freight April", "amount": "30900.00", "direction": "INFLOW", "reference_id": "TR04", "counterparty": "Local Traders"},
        {"date": "2026-05-25", "description": "Diesel and repair charges paid", "amount": "11500.00", "direction": "OUTFLOW", "reference_id": "DL05", "counterparty": "Service Garage"},
        {"date": "2026-06-25", "description": "Transport freight June", "amount": "32800.00", "direction": "INFLOW", "reference_id": "TR06", "counterparty": "Local Traders"},
    ]), "cashbook")

    # --- 7. BR-007 Anjaneyulu P (Repair Worker) ---
    _insert_borrower(conn, {
        "borrower_id": "BR-007", "name": "Anjaneyulu P", "contact": "XXXXXX8891",
        "village": "Eluru (Fictional)", "district": "Eluru",
        "occupation": "Repair Worker", "activity_type": "Repair",
        "start": "2026-01-01", "end": "2026-06-30", "declared_inflow": "21000.00",
        "remarks": "Repair workshop receipts with one unexplained cash deposit and one family transfer.",
    })
    d7 = SYNTHETIC_DOCS_DIR / "BR-007"
    _register_doc(conn, "BR-007", _write_txt(d7 / "br007_repair_note.txt", [
        "2026-01-12 | Motor repair charges customer payment | 19200.00 | INFLOW | REF:RP01",
        "2026-02-14 | Spare parts inventory purchase | 6800.00 | OUTFLOW | REF:SP02",
        "2026-03-11 | Puncture repair and pump service | 20400.00 | INFLOW | REF:RP03",
        "2026-04-16 | Cash deposit unknown source | 25000.00 | INFLOW | REF:UK04",
        "2026-05-15 | Repair charges May receipts | 18900.00 | INFLOW | REF:RP05",
        "2026-06-12 | Brother transfer family support | 10000.00 | INFLOW | REF:FM06",
    ]), "handwritten_note")

    # --- 8. BR-008 Kavitha N (Dairy Farmer — clean normal case) ---
    _insert_borrower(conn, {
        "borrower_id": "BR-008", "name": "Kavitha N", "contact": "XXXXXX9104",
        "village": "Rajahmundry Rural (Fictional)", "district": "East Godavari",
        "occupation": "Dairy Farmer", "activity_type": "Dairy",
        "dairy": "4 cows, daily Dodla Dairy supply",
        "start": "2026-01-01", "end": "2026-06-30", "declared_inflow": "20000.00",
    })
    d8 = SYNTHETIC_DOCS_DIR / "BR-008"
    _register_doc(conn, "BR-008", _write_csv(d8 / "br008_dairy_settlements.csv", [
        {"date": "2026-01-08", "description": "Dodla Dairy milk payment", "amount": "19500.00", "direction": "INFLOW", "reference_id": "DD01", "counterparty": "Dodla Dairy"},
        {"date": "2026-01-12", "description": "Cattle feed purchase", "amount": "6200.00", "direction": "OUTFLOW", "reference_id": "CF01", "counterparty": "Feed Depot"},
        {"date": "2026-02-08", "description": "Dodla Dairy milk payment", "amount": "20100.00", "direction": "INFLOW", "reference_id": "DD02", "counterparty": "Dodla Dairy"},
        {"date": "2026-03-08", "description": "Dodla Dairy milk payment", "amount": "19800.00", "direction": "INFLOW", "reference_id": "DD03", "counterparty": "Dodla Dairy"},
        {"date": "2026-04-08", "description": "Dodla Dairy milk payment", "amount": "20400.00", "direction": "INFLOW", "reference_id": "DD04", "counterparty": "Dodla Dairy"},
        {"date": "2026-05-08", "description": "Dodla Dairy milk payment", "amount": "20900.00", "direction": "INFLOW", "reference_id": "DD05", "counterparty": "Dodla Dairy"},
        {"date": "2026-06-08", "description": "Dodla Dairy milk payment", "amount": "20200.00", "direction": "INFLOW", "reference_id": "DD06", "counterparty": "Dodla Dairy"},
    ]), "dairy_receipt")

    # --- 9. BR-009 Subba Reddy (Tenant Cultivator — conflicting UPI ref amount) ---
    _insert_borrower(conn, {
        "borrower_id": "BR-009", "name": "Subba Reddy", "contact": "XXXXXX4415",
        "village": "Nandyal (Fictional)", "district": "Nandyal",
        "occupation": "Tenant Cultivator", "activity_type": "Agriculture",
        "agri": "Tenant cotton cultivation (3 acres)",
        "start": "2026-01-01", "end": "2026-06-30", "declared_inflow": "24000.00",
    })
    d9 = SYNTHETIC_DOCS_DIR / "BR-009"
    _register_doc(conn, "BR-009", _write_csv(d9 / "br009_upi_cotton.csv", [
        {"date": "2026-02-10", "description": "Cotton mandi sale receipt", "amount": "45000.00", "direction": "INFLOW", "reference_id": "UPIREF9901", "counterparty": "Nandyal Cotton Yard"},
        {"date": "2026-03-14", "description": "Pesticide and fertiliser", "amount": "8200.00", "direction": "OUTFLOW", "reference_id": "INP0314", "counterparty": "Agri Store"},
    ]), "upi_summary")
    _register_doc(conn, "BR-009", _write_txt(d9 / "br009_cashbook_conflict.txt", [
        "2026-02-10 | Patti sale cotton mandi | 42500.00 | INFLOW | REF:UPIREF9901",
        "2026-04-12 | Advance received from buyer | 15000.00 | INFLOW | REF:ADV0412",
    ]), "cashbook")

    # --- 10. BR-010 Mallikarjuna S (Small Trader & Agri Labourer — missing dates) ---
    _insert_borrower(conn, {
        "borrower_id": "BR-010", "name": "Mallikarjuna S", "contact": "XXXXXX1103",
        "village": "Kurnool Rural (Fictional)", "district": "Kurnool",
        "occupation": "Agricultural Labourer", "activity_type": "Small Trader",
        "start": "2026-01-01", "end": "2026-06-30", "declared_inflow": "15000.00",
    })
    d10 = SYNTHETIC_DOCS_DIR / "BR-010"
    _register_doc(conn, "BR-010", _write_csv(d10 / "br010_mixed_records.csv", [
        {"date": "2026-01-19", "description": "Kuli dabbulu agricultural labour wages", "amount": "8500.00", "direction": "INFLOW", "reference_id": "LAB01"},
        {"date": "", "description": "Shop sales weekly market santha", "amount": "6200.00", "direction": "INFLOW", "reference_id": "SNT02"},
        {"date": "2026-03-11", "description": "Govt subsidy welfare benefit", "amount": "4500.00", "direction": "INFLOW", "reference_id": "DBT03"},
        {"date": "2026-04-18", "description": "Family transfer from sister", "amount": "7000.00", "direction": "INFLOW", "reference_id": "FAM04"},
        {"date": "2026-05-21", "description": "Kuli dabbulu harvest labour", "amount": "9800.00", "direction": "INFLOW", "reference_id": "LAB05"},
    ]), "cashbook")

    # Run the real 4-agent Coordinator pipeline on every seeded borrower
    for bid in ("BR-001", "BR-002", "BR-003", "BR-004", "BR-005", "BR-006", "BR-007", "BR-008", "BR-009", "BR-010"):
        run_coordinator_pipeline(conn, bid, reprocess_docs=True)

    # Record initial audit seed marker
    log_audit(
        conn, None, "SYSTEM_SEED", "SEEDER",
        "Seeded 10 fictional synthetic borrowers (incl. BR-001 Ramesh Kumar twist case) and 6 versioned KB docs (1 superseded).",
    )
    return {"seeded": True, "kb_docs_indexed": kb_count, "borrowers": 10}
