"""Telugu, Romanised Telugu & English normalisation + date/currency parsing (deterministic)."""
from __future__ import annotations

import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from app.config import LEXICON_PATH

_TELUGU_CHAR_RE = re.compile(r"[\u0C00-\u0C7F]")
_ROMANISED_HINT_RE = re.compile(
    r"\b(palu|paalu|dabbulu|panta|dhanyam|vari|mirchi|patti|eravulu|eruvulu|vittanalu|"
    r"pashuvula|meta|amma|nanna|anna|pampindi|pamparu|pampadu|intiki|kuli|appu|ammakam|"
    r"vachayi|konnanu|tisukunnanu|kooragayalu|pantu|bidda|bhaga|rythu)\b",
    re.IGNORECASE,
)

_DATE_FORMATS = [
    "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y",
    "%Y/%m/%d", "%d-%b-%Y", "%d %b %Y", "%d %B %Y",
    "%b %d, %Y", "%d-%m-%y", "%d/%m/%y",
]

_DATE_REGEX = re.compile(
    r"\b(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b"
)

_AMOUNT_REGEX = re.compile(
    r"(?:INR|Rs\.?|₹)?\s*([+-]?\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|[+-]?\d+(?:\.\d{1,2})?)",
    re.IGNORECASE,
)

_LEXICON_CACHE: list[dict[str, Any]] | None = None


def load_lexicon() -> list[dict[str, Any]]:
    global _LEXICON_CACHE
    if _LEXICON_CACHE is None:
        if LEXICON_PATH.exists():
            data = json.loads(LEXICON_PATH.read_text(encoding="utf-8"))
            _LEXICON_CACHE = data.get("entries", [])
        else:
            _LEXICON_CACHE = []
    return _LEXICON_CACHE


def detect_language(text: str) -> str:
    if not text or not text.strip():
        return "en"
    has_te = bool(_TELUGU_CHAR_RE.search(text))
    has_latin = bool(re.search(r"[A-Za-z]", text))
    has_rom_te = bool(_ROMANISED_HINT_RE.search(text))
    if has_te and has_latin:
        return "mixed"
    if has_te:
        return "te"
    if has_rom_te:
        return "te-Latn"
    return "en"


def normalise_date(raw: str | None) -> tuple[str | None, str | None]:
    """Return (YYYY-MM-DD, YYYY-MM) or (None, None) if missing/invalid."""
    if not raw:
        return None, None
    s = str(raw).strip()
    m = _DATE_REGEX.search(s)
    candidate = m.group(1) if m else s
    candidate = re.sub(r"\s+", " ", candidate.strip())
    for fmt in _DATE_FORMATS:
        try:
            dt = datetime.strptime(candidate, fmt)
            if 1990 <= dt.year <= 2035:
                return dt.strftime("%Y-%m-%d"), dt.strftime("%Y-%m")
        except ValueError:
            continue
    return None, None


def normalise_amount(raw: str | int | float | Decimal | None) -> Decimal | None:
    """Parse INR/₹/Rs/comma-formatted Indian amounts into exact Decimal (positive magnitude)."""
    if raw is None:
        return None
    if isinstance(raw, Decimal):
        return abs(raw).quantize(Decimal("0.01"))
    s = str(raw).strip()
    if not s or s.lower() in {"nan", "none", "null", "-", "?", "unclear", "n/a"}:
        return None
    # Strip currency markers and trailing CR/DR
    cleaned = re.sub(r"(?i)(?:INR|Rs\.?|₹|CR|DR|credit|debit|\s)+", "", s)
    cleaned = cleaned.replace(",", "")
    # Handle parentheses as negative
    if cleaned.startswith("(") and cleaned.endswith(")"):
        cleaned = cleaned[1:-1]
    try:
        val = Decimal(cleaned)
        if val == Decimal("0"):
            return Decimal("0.00")
        return abs(val).quantize(Decimal("0.01"))
    except InvalidOperation:
        m = _AMOUNT_REGEX.search(s)
        if m:
            try:
                return abs(Decimal(m.group(1).replace(",", ""))).quantize(Decimal("0.01"))
            except InvalidOperation:
                return None
        return None


def match_lexicon(text: str) -> dict[str, Any] | None:
    """Match Telugu, Romanised Telugu, or English rural financial terms."""
    if not text:
        return None
    lowered = text.lower().strip()
    best: dict[str, Any] | None = None
    best_len = 0
    for entry in load_lexicon():
        for pat in entry.get("patterns", []):
            p_low = pat.lower()
            if p_low in lowered and len(p_low) > best_len:
                best = {
                    **entry,
                    "matched_term": pat,
                }
                best_len = len(p_low)
    return best


def normalise_description(text: str) -> dict[str, Any]:
    """Return detected language, normalised English meaning, lexicon hint, and uncertainty."""
    raw = (text or "").strip()
    lang = detect_language(raw)
    hit = match_lexicon(raw)

    if hit:
        english = hit["english"]
        if lang in {"te", "te-Latn", "mixed"}:
            normalised = f"{english} (matched: {hit['matched_term']})"
        else:
            normalised = raw
        return {
            "original_text": raw,
            "detected_language": lang,
            "normalised_english": normalised,
            "suggested_category": hit["category"],
            "suggested_direction": hit["direction"],
            "seasonality_hint": hit.get("seasonality_hint"),
            "kb_doc_id": hit["kb_doc_id"],
            "rule_id": hit["rule_id"],
            "confidence": float(hit["confidence"]),
            "translation_uncertain": hit["category"] == "UNKNOWN",
        }

    # Preserve ambiguity — never invent meaning for unknown Telugu/English notes
    return {
        "original_text": raw,
        "detected_language": lang,
        "normalised_english": raw if lang == "en" else f"[Translation uncertain — original preserved]: {raw}",
        "suggested_category": None,
        "suggested_direction": None,
        "seasonality_hint": None,
        "kb_doc_id": "KB-004@v1" if lang != "en" else "KB-001@v2",
        "rule_id": "R-TEL-06" if lang != "en" else "R-CAT-09",
        "confidence": 0.35,
        "translation_uncertain": lang != "en",
    }
