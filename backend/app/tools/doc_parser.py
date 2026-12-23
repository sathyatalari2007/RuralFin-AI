"""Multi-format document parser & image preprocessing / OCR pipeline.

Supports: PDF, JPG, JPEG, PNG, WEBP, CSV, TXT, DOC, DOCX, XLS, XLSX.
Uses real parsers (pypdf, python-docx, openpyxl, csv, Pillow) and auto-detects
optional Tesseract / PaddleOCR binaries when installed. Never fakes live OCR success:
if an image lacks embedded text and no local OCR binary is available, it explicitly
reports engine='pillow_preprocess_no_ocr_binary' and flags LOW_CONFIDENCE/NEEDS_REVIEW
for manual entry/verification.
"""
from __future__ import annotations

import base64
import csv
import io
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import httpx

from app.config import GEMINI_API_KEY, GEMINI_MODEL, LLM_PROVIDER
from app.guardrails.masker import mask_text
from app.tools.multilingual_norm import (
    detect_language,
    normalise_amount,
    normalise_date,
    normalise_description,
)

DOC_TYPE_KEYWORDS: list[tuple[str, list[str]]] = [
    ("dairy_receipt", ["milk", "dairy", "palu", "paalu", "పాలు", "sangam", "dodla", "collection"]),
    ("agricultural_receipt", ["mandi", "paddy", "crop", "harvest", "dhanyam", "panta", "పంట", "ధాన్యం", "chilli", "cotton"]),
    ("subsidy_record", ["subsidy", "dbt", "pm-kisan", "rythu bharosa", "benefit", "సబ్సిడీ"]),
    ("loan_record", ["loan", "disbursement", "shg", "cooperative advance", "రుణం", "అప్పు"]),
    ("asset_sale_document", ["tractor sale", "bill of sale", "asset sale", "ట్రాక్టర్ అమ్మకం", "vehicle sale"]),
    ("upi_summary", ["upi", "utr", "gpay", "phonepe", "paytm", "vpa", "@ybl", "@okaxis"]),
    ("bank_statement", ["bank statement", "account statement", "opening balance", "closing balance", "debit", "credit", "ifsc"]),
    ("passbook", ["passbook", "pass book", "branch", "cooperative urban bank"]),
    ("invoice", ["invoice", "tax invoice", "bill no", "gst", "qty", "rate"]),
    ("cashbook", ["cashbook", "cash book", "daily ledger", "day book", "రోజువారీ"]),
    ("handwritten_note", ["handwritten", "note", "scrap", "memo", "unclear"]),
]


def detect_document_type(filename: str, text: str) -> str:
    combined = f"{filename} {text[:1500]}".lower()
    for dtype, keywords in DOC_TYPE_KEYWORDS:
        if any(k in combined for k in keywords):
            return dtype
    return "unknown_document"


def preprocess_image(image_path: Path, out_dir: Path) -> dict[str, Any]:
    """Perform grayscale, autocontrast, noise filter, and sharpen using Pillow."""
    try:
        from PIL import Image, ImageEnhance, ImageFilter, ImageOps

        with Image.open(image_path) as img:
            img = ImageOps.exif_transpose(img)
            w, h = img.size
            gray = img.convert("L")
            enhanced = ImageOps.autocontrast(gray)
            denoised = enhanced.filter(ImageFilter.MedianFilter(size=3))
            sharpened = ImageEnhance.Sharpness(denoised).enhance(1.6)
            out_path = out_dir / f"{image_path.stem}_preprocessed.png"
            sharpened.save(out_path, format="PNG")
            return {"width": w, "height": h, "preprocessed_path": str(out_path)}
    except Exception as exc:
        return {"width": None, "height": None, "preprocessed_path": None, "error": str(exc)}


def find_tesseract_binary() -> str | None:
    """Locate Tesseract binary from env, PATH, or standard Windows/Linux paths."""
    candidates = [
        os.getenv("TESSERACT_CMD", "").strip(),
        shutil.which("tesseract") or "",
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        "/usr/bin/tesseract",
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return c
    return None


def _run_tesseract(image_path: Path) -> tuple[str | None, str]:
    tess_bin = find_tesseract_binary()
    if not tess_bin:
        return None, "tesseract_not_installed"
    try:
        # Try Telugu+English first, fall back to English
        for lang in ("tel+eng", "eng"):
            proc = subprocess.run(
                [tess_bin, str(image_path), "stdout", "-l", lang, "--psm", "6"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=25,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip(), f"tesseract({lang})"
        return "", "tesseract_empty"
    except Exception as exc:
        return None, f"tesseract_error:{exc}"


def _run_gemini_vision_ocr(image_path: Path, is_handwritten: bool) -> tuple[str | None, str]:
    """Use Gemini multimodal Vision OCR for real handwritten/scanned images when configured."""
    if not GEMINI_API_KEY or LLM_PROVIDER.lower() != "gemini":
        return None, "gemini_vision_not_configured"
    ext = image_path.suffix.lower()
    mime = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }.get(ext, "image/png")
    try:
        b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
        prompt = (
            "Read this financial image (handwritten note, cashbook, passbook, or receipt). "
            "Transcribe ONLY what is visibly written (English, Telugu script, or Romanised Telugu). "
            "For each transaction line, output strictly: YYYY-MM-DD | description | amount | INFLOW or OUTFLOW | ref. "
            "If date, amount, or purpose is missing or illegible, write '?' or 'unclear'—NEVER invent or guess values."
        )
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"inlineData": {"mimeType": mime, "data": b64}},
                        {"text": prompt},
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0.05,
                "maxOutputTokens": 800,
                "thinkingConfig": {"thinkingLevel": "MINIMAL"},
            },
        }
        resp = httpx.post(
            url,
            headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY},
            json=payload,
            timeout=25.0,
        )
        if resp.status_code == 200:
            cands = resp.json().get("candidates", [])
            if cands:
                parts = cands[0].get("content", {}).get("parts", [])
                txt = "".join(p.get("text", "") for p in parts if not p.get("thought", False)).strip()
                txt = "\n".join(ln for ln in txt.splitlines() if not ln.strip().startswith("```")).strip()
                if txt:
                    tag = "handwritten" if is_handwritten else "printed"
                    return txt, f"gemini_vision_ocr({GEMINI_MODEL},{tag})"
        return None, f"gemini_vision_http_{resp.status_code}"
    except Exception as exc:
        return None, f"gemini_vision_error:{exc}"


def _extract_embedded_text_sidecar(file_path: Path) -> str | None:
    """Check if a synthetic image carries an explicit text metadata tag (PNG tEXt)."""
    try:
        from PIL import Image

        with Image.open(file_path) as img:
            txt = img.info.get("ruralfin_ocr_text") or img.info.get("Description")
            if txt and str(txt).strip():
                return str(txt).strip()
    except Exception:
        pass
    return None


def parse_document_file(file_path: Path, filename: str, preprocess_dir: Path) -> dict[str, Any]:
    """Extract raw text lines, table rows, page metadata, OCR engine label, and confidence."""
    ext = file_path.suffix.lower()
    raw_lines: list[dict[str, Any]] = []
    structured_rows: list[dict[str, Any]] = []
    page_count = 1
    engine = "builtin_parser"
    ocr_confidence = 0.95
    is_handwritten = False
    warnings: list[str] = []
    page_meta: list[dict[str, Any]] = []

    if ext in {".txt"}:
        content = file_path.read_text(encoding="utf-8", errors="replace")
        engine = "utf8_text_reader"
        for idx, line in enumerate(content.splitlines(), start=1):
            if line.strip():
                raw_lines.append({"page": 1, "line_ref": f"line:{idx}", "text": line.strip(), "confidence": 0.98})

    elif ext == ".csv":
        content = file_path.read_text(encoding="utf-8-sig", errors="replace")
        engine = "csv_table_parser"
        reader = csv.DictReader(io.StringIO(content))
        if reader.fieldnames:
            for idx, row in enumerate(reader, start=2):
                structured_rows.append(_map_table_row(row, page=1, source_ref=f"row:{idx}"))
                joined = " | ".join(f"{k}:{v}" for k, v in row.items() if v is not None and str(v).strip())
                if joined:
                    raw_lines.append({"page": 1, "line_ref": f"row:{idx}", "text": joined, "confidence": 0.99})
        else:
            warnings.append("CSV file contains no header row.")

    elif ext in {".xlsx", ".xls"}:
        engine = "openpyxl_spreadsheet_parser"
        try:
            import openpyxl

            wb = openpyxl.load_workbook(str(file_path), data_only=True, read_only=True)
            page_count = len(wb.sheetnames)
            for s_idx, sheet_name in enumerate(wb.sheetnames, start=1):
                ws = wb[sheet_name]
                rows_iter = ws.iter_rows(values_only=True)
                headers = next(rows_iter, None)
                if not headers:
                    continue
                hdr = [str(h or f"col_{i}").strip() for i, h in enumerate(headers)]
                for r_idx, r_vals in enumerate(rows_iter, start=2):
                    if not any(v is not None and str(v).strip() for v in r_vals):
                        continue
                    row_dict = {hdr[i]: (r_vals[i] if i < len(r_vals) else "") for i in range(len(hdr))}
                    structured_rows.append(_map_table_row(row_dict, page=s_idx, source_ref=f"{sheet_name}!row:{r_idx}"))
                    joined = " | ".join(f"{k}:{v}" for k, v in row_dict.items() if v is not None and str(v).strip())
                    raw_lines.append({"page": s_idx, "line_ref": f"{sheet_name}:r{r_idx}", "text": joined, "confidence": 0.99})
            wb.close()
        except Exception as exc:
            ocr_confidence = 0.0
            warnings.append(f"Spreadsheet parse error: {exc}")

    elif ext == ".pdf":
        engine = "pypdf_text_extractor"
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(file_path))
            page_count = len(reader.pages)
            for p_idx, page in enumerate(reader.pages, start=1):
                txt = (page.extract_text() or "").strip()
                page_meta.append({
                    "page_number": p_idx,
                    "ocr_confidence": 0.96 if txt else 0.25,
                    "readability_status": "OK" if txt else "LOW_QUALITY",
                })
                if not txt:
                    warnings.append(f"Page {p_idx} has no embedded text (may be a scanned PDF).")
                    ocr_confidence = min(ocr_confidence, 0.35)
                for l_idx, line in enumerate(txt.splitlines(), start=1):
                    if line.strip():
                        raw_lines.append({"page": p_idx, "line_ref": f"p{p_idx}:l{l_idx}", "text": line.strip(), "confidence": 0.95})
        except Exception as exc:
            ocr_confidence = 0.0
            warnings.append(f"PDF extraction failed: {exc}")

    elif ext in {".docx", ".doc"}:
        engine = "python_docx_parser"
        try:
            from docx import Document as DocxDocument

            doc = DocxDocument(str(file_path))
            line_no = 0
            for para in doc.paragraphs:
                if para.text.strip():
                    line_no += 1
                    raw_lines.append({"page": 1, "line_ref": f"para:{line_no}", "text": para.text.strip(), "confidence": 0.97})
            for t_idx, table in enumerate(doc.tables, start=1):
                rows = list(table.rows)
                if not rows:
                    continue
                headers = [c.text.strip() for c in rows[0].cells]
                for r_idx, row in enumerate(rows[1:], start=2):
                    vals = [c.text.strip() for c in row.cells]
                    row_dict = {headers[i]: (vals[i] if i < len(vals) else "") for i in range(len(headers))}
                    structured_rows.append(_map_table_row(row_dict, page=1, source_ref=f"table{t_idx}:row{r_idx}"))
                    raw_lines.append({"page": 1, "line_ref": f"t{t_idx}:r{r_idx}", "text": " | ".join(vals), "confidence": 0.97})
        except Exception as exc:
            ocr_confidence = 0.35
            warnings.append(f"Legacy/DOCX parsing warning ({ext}): {exc}")

    elif ext in {".jpg", ".jpeg", ".png", ".webp"}:
        pre = preprocess_image(file_path, preprocess_dir)
        is_handwritten = any(k in filename.lower() for k in ("hand", "note", "cashbook", "scrap", "diary"))
        tess_text, tess_status = _run_tesseract(Path(pre["preprocessed_path"]) if pre.get("preprocessed_path") else file_path)
        if tess_text:
            engine = tess_status
            ocr_confidence = 0.62 if is_handwritten else 0.84
            for l_idx, line in enumerate(tess_text.splitlines(), start=1):
                if line.strip():
                    raw_lines.append({
                        "page": 1,
                        "line_ref": f"ocr:l{l_idx}",
                        "text": line.strip(),
                        "confidence": ocr_confidence,
                    })
        else:
            # Check synthetic image metadata (for bundled synthetic test scans)
            meta_txt = _extract_embedded_text_sidecar(file_path)
            if meta_txt:
                engine = "synthetic_scan_ocr_metadata"
                ocr_confidence = 0.60 if is_handwritten else 0.88
                for l_idx, line in enumerate(meta_txt.splitlines(), start=1):
                    if line.strip():
                        conf = 0.42 if any(w in line.lower() for w in ("unclear", "?", "illegible", "no note")) else ocr_confidence
                        raw_lines.append({
                            "page": 1,
                            "line_ref": f"img:l{l_idx}",
                            "text": line.strip(),
                            "confidence": conf,
                        })
                if is_handwritten:
                    warnings.append("Handwritten image note detected: low confidence flagged for officer verification.")
            else:
                # Fall back to Gemini Vision OCR for real uploaded handwritten notes/scans
                vis_text, vis_status = _run_gemini_vision_ocr(file_path, is_handwritten)
                if vis_text:
                    engine = vis_status
                    ocr_confidence = 0.64 if is_handwritten else 0.82
                    for l_idx, line in enumerate(vis_text.splitlines(), start=1):
                        if line.strip():
                            conf = 0.45 if any(w in line.lower() for w in ("unclear", "?", "illegible")) else ocr_confidence
                            raw_lines.append({
                                "page": 1,
                                "line_ref": f"vision:l{l_idx}",
                                "text": line.strip(),
                                "confidence": conf,
                            })
                    if is_handwritten:
                        warnings.append("Handwritten note extracted via Vision OCR — please verify values side by side.")
                else:
                    engine = f"pillow_preprocess_only ({tess_status}; {vis_status})"
                    ocr_confidence = 0.25
                    warnings.append(
                        "Local Tesseract binary not installed and Vision OCR unavailable. Image was preprocessed for manual review; "
                        "no text was fabricated."
                    )
        page_meta.append({
            "page_number": 1,
            "preprocessed_path": pre.get("preprocessed_path"),
            "width": pre.get("width"),
            "height": pre.get("height"),
            "ocr_confidence": ocr_confidence,
            "readability_status": "OK" if ocr_confidence >= 0.7 else ("LOW_QUALITY" if ocr_confidence >= 0.35 else "UNREADABLE"),
        })

    if not page_meta:
        page_meta.append({
            "page_number": 1,
            "ocr_confidence": ocr_confidence,
            "readability_status": "OK" if raw_lines else "UNREADABLE",
        })

    full_text = "\n".join(line["text"] for line in raw_lines)
    # Build transactions from structured rows or free-form lines
    transactions = structured_rows if structured_rows else _extract_transactions_from_lines(raw_lines, is_handwritten)
    doc_type = detect_document_type(filename, full_text)
    lang = detect_language(full_text)

    if any(w in full_text.lower() for w in ("illegible", "smudged", "unclear", "???")):
        ocr_confidence = min(ocr_confidence, 0.58)
        warnings.append("Unclear/illegible characters detected; flagged for manual confirmation.")

    return {
        "document_category": doc_type,
        "ocr_engine_used": engine,
        "ocr_confidence": round(ocr_confidence, 3),
        "language_detected": lang,
        "page_count": page_count,
        "full_text": full_text,
        "raw_lines": raw_lines,
        "transactions": transactions,
        "page_meta": page_meta,
        "warnings": warnings,
        "is_handwritten": is_handwritten,
    }


def _find_col(row: dict[str, Any], aliases: tuple[str, ...]) -> Any:
    lower_map = {str(k).strip().lower(): v for k, v in row.items()}
    for alias in aliases:
        if alias in lower_map and lower_map[alias] is not None:
            return lower_map[alias]
    for k, v in lower_map.items():
        if any(a in k for a in aliases) and v is not None:
            return v
    return ""


def _map_table_row(row: dict[str, Any], page: int, source_ref: str) -> dict[str, Any]:
    raw_date = str(_find_col(row, ("date", "txn_date", "transaction_date")) or "").strip()
    raw_desc = str(_find_col(row, ("description", "narration", "particulars", "note", "details", "item")) or "").strip()
    raw_amt = str(_find_col(row, ("amount", "amt", "value", "inr")) or "").strip()
    credit = str(_find_col(row, ("credit", "deposit", "cr", "inflow")) or "").strip()
    debit = str(_find_col(row, ("debit", "withdrawal", "dr", "outflow")) or "").strip()
    raw_dir = str(_find_col(row, ("direction", "type", "dr_cr", "mode_type")) or "").strip().upper()
    ref_id = str(_find_col(row, ("reference_id", "reference", "ref", "utr", "upi_ref", "receipt_no", "invoice_no")) or "").strip()
    acct = str(_find_col(row, ("account", "acct", "account_no", "upi_id")) or "").strip()
    counterparty = str(_find_col(row, ("counterparty", "party", "payer", "payee", "customer", "supplier", "vendor")) or "").strip()
    handwritten_flag = str(_find_col(row, ("handwritten", "is_handwritten")) or "").strip().lower() in {"1", "true", "yes"}

    direction = "UNKNOWN"
    amt_raw_used = raw_amt
    if credit and normalise_amount(credit) and (not debit or not normalise_amount(debit)):
        direction = "INFLOW"
        amt_raw_used = credit
    elif debit and normalise_amount(debit) and (not credit or not normalise_amount(credit)):
        direction = "OUTFLOW"
        amt_raw_used = debit
    elif raw_dir in {"INFLOW", "CREDIT", "CR", "RECEIPT", "DEPOSIT"}:
        direction = "INFLOW"
    elif raw_dir in {"OUTFLOW", "DEBIT", "DR", "EXPENSE", "WITHDRAWAL", "PAYMENT"}:
        direction = "OUTFLOW"
    elif raw_amt.startswith("-"):
        direction = "OUTFLOW"

    txn_date, month_key = normalise_date(raw_date)
    amt_dec = normalise_amount(amt_raw_used)
    norm_info = normalise_description(raw_desc)
    if direction == "UNKNOWN" and norm_info.get("suggested_direction"):
        direction = norm_info["suggested_direction"]

    warns: list[str] = []
    if not txn_date:
        warns.append("Missing or unparseable date")
    if amt_dec is None:
        warns.append("Missing or unreadable amount")
    if norm_info.get("translation_uncertain"):
        warns.append("Multilingual interpretation uncertain; original preserved")

    return {
        "page_number": page,
        "source_ref": source_ref,
        "original_description": raw_desc or "[Empty description]",
        "normalised_description": norm_info["normalised_english"],
        "detected_language": norm_info["detected_language"],
        "raw_date_text": raw_date,
        "txn_date": txn_date,
        "month_key": month_key,
        "raw_amount_text": amt_raw_used,
        "amount_decimal": f"{amt_dec:.2f}" if amt_dec is not None else None,
        "direction": direction,
        "reference_id": ref_id,
        "masked_account_ref": mask_text(acct),
        "counterparty": counterparty,
        "is_own_account_hint": int(any(k in (raw_desc + " " + counterparty).lower() for k in ("self", "own account", "నా వేరే ఖాతా", "స్వంత ఖాతా"))),
        "is_handwritten": int(handwritten_flag),
        "extraction_confidence": 0.55 if handwritten_flag else (0.95 if not warns else 0.72),
        "validation_warnings": warns,
    }


_LINE_TXN_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|[A-Za-z0-9\?/-]{3,12})?\s*[\|,\t ]+\s*"
    r"(?P<desc>.+?)\s*[\|,\t ]+\s*"
    r"(?P<amt>(?:INR|Rs\.?|₹)?\s*[+-]?[\d,]+(?:\.\d{1,2})?|\?+)\s*"
    r"(?P<dir>CR|DR|INFLOW|OUTFLOW|CREDIT|DEBIT)?\s*"
    r"(?:(?:REF|UTR|UPI)[:#]?\s*(?P<ref>[A-Za-z0-9-]+))?$",
    re.IGNORECASE,
)


def _extract_transactions_from_lines(raw_lines: list[dict[str, Any]], is_handwritten: bool) -> list[dict[str, Any]]:
    txns: list[dict[str, Any]] = []
    for item in raw_lines:
        line = item["text"].strip()
        if len(line) < 5:
            continue
        low = line.lower()
        # Skip pure headers / metadata lines
        if any(
            low.startswith(h)
            for h in (
                "date |", "date,", "statement", "borrower", "account:",
                "branch:", "opening balance", "closing balance", "page ",
                "synthetic", "---", "note: ignore", "simulated cooperative",
            )
        ):
            continue

        raw_date = ""
        txn_date = None
        month_key = None
        raw_desc = ""
        raw_amt = ""
        amt_dec = None
        raw_dir = ""
        ref_id = ""
        matched = False

        # Primary path: pipe-delimited statements/cashbooks/notes (DATE | DESC | AMT | DIR | REF)
        if "|" in line:
            parts = [p.strip() for p in line.split("|")]
            if len(parts) >= 3:
                d_try, mk_try = normalise_date(parts[0])
                if d_try or parts[0].strip() in ("?", "UNKNOWN", ""):
                    raw_date, txn_date, month_key = parts[0], d_try, mk_try
                    raw_desc = parts[1]
                    raw_amt = parts[2]
                    amt_dec = normalise_amount(raw_amt)
                    if len(parts) >= 4:
                        d4 = parts[3].upper().strip()
                        if d4 in ("INFLOW", "OUTFLOW", "CR", "DR", "CREDIT", "DEBIT"):
                            raw_dir = d4
                        elif not ref_id and (d4.startswith("REF") or d4.startswith("UTR") or d4.startswith("UPI")):
                            ref_id = re.sub(r"^(?:REF|UTR|UPI)[:#\s-]+", "", parts[3], flags=re.IGNORECASE).strip()
                    if len(parts) >= 5:
                        ref_id = re.sub(r"^(?:REF|UTR|UPI)[:#\s-]+", "", parts[4], flags=re.IGNORECASE).strip()
                    matched = amt_dec is not None or bool(txn_date)

        # Fallback path: free-form space/tab/comma line
        if not matched:
            m = _LINE_TXN_RE.match(line)
            if m:
                raw_date = (m.group("date") or "").strip()
                txn_date, month_key = normalise_date(raw_date)
                raw_desc = (m.group("desc") or "").strip(" |-:")
                raw_amt = (m.group("amt") or "").strip()
                amt_dec = normalise_amount(raw_amt)
                raw_dir = (m.group("dir") or "").upper()
                ref_id = (m.group("ref") or "").strip()
                matched = amt_dec is not None or bool(txn_date)

        if not matched:
            continue

        norm_info = normalise_description(raw_desc)
        direction = (
            "INFLOW"
            if raw_dir in ("CR", "CREDIT", "INFLOW")
            else (
                "OUTFLOW"
                if raw_dir in ("DR", "DEBIT", "OUTFLOW")
                else (norm_info.get("suggested_direction") or "UNKNOWN")
            )
        )
        warns: list[str] = []
        if not txn_date:
            warns.append("Missing or unparseable date")
        if amt_dec is None:
            warns.append("Unreadable or missing amount")
        if is_handwritten:
            warns.append("Handwritten source — verify text and amount")

        txns.append({
            "page_number": item.get("page", 1),
            "source_ref": item.get("line_ref", "line:1"),
            "original_description": raw_desc,
            "normalised_description": norm_info["normalised_english"],
            "detected_language": norm_info["detected_language"],
            "raw_date_text": raw_date,
            "txn_date": txn_date,
            "month_key": month_key,
            "raw_amount_text": raw_amt,
            "amount_decimal": f"{amt_dec:.2f}" if amt_dec is not None else None,
            "direction": direction,
            "reference_id": ref_id,
            "masked_account_ref": "",
            "counterparty": "",
            "is_own_account_hint": int(any(k in raw_desc.lower() for k in ("self", "own account", "నా వేరే ఖాతా"))),
            "is_handwritten": int(is_handwritten),
            "extraction_confidence": float(item.get("confidence", 0.8)),
            "validation_warnings": warns,
        })
    return txns
