"""Mask account-like numbers, UPI handles, phone numbers and card-like IDs in UI/API outputs."""
from __future__ import annotations

import re

# Matches 9-18 digit bank/account numbers
_ACCOUNT_RE = re.compile(r"\b(\d{5,14})(\d{4})\b")
# Matches 10-digit Indian phone numbers
_PHONE_RE = re.compile(r"\b([6-9]\d{5})(\d{4})\b")
# Matches UPI handles like user@ybl / name.123@okaxis
_UPI_RE = re.compile(r"\b([a-zA-Z0-9._-]{2})([a-zA-Z0-9._-]*)(@[a-zA-Z]{2,})\b")
# Matches IFSC-like codes SBIN0001234
_IFSC_RE = re.compile(r"\b([A-Z]{4}0)(\d{2})(\d{4})\b")


def mask_identifier(value: str | None) -> str:
    if not value:
        return ""
    s = str(value).strip()
    if len(s) <= 4:
        return "X" * len(s)
    if "@" in s:
        user, domain = s.split("@", 1)
        prefix = user[:2] if len(user) >= 2 else user[:1]
        return f"{prefix}***@{domain}"
    return f"XXXX-XXXX-{s[-4:]}"


def mask_text(text: str | None) -> str:
    if not text:
        return ""
    out = _IFSC_RE.sub(r"\1XX\3", str(text))
    out = _UPI_RE.sub(r"\1***\3", out)
    out = _PHONE_RE.sub(r"XXXXXX\2", out)
    out = _ACCOUNT_RE.sub(r"XXXX-XXXX-\2", out)
    return out
