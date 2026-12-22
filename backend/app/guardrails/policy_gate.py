"""Deterministic safety guardrails: refuse credit-decision requests cleanly."""
from __future__ import annotations

import re
from typing import Any

CREDIT_DECISION_PATTERNS: list[tuple[str, str]] = [
    (r"\bcredit\s*score\b|\bcibil\b|\bscore\s+this\s+borrower\b|\brisk\s+score\b", "CREDIT_SCORE_REQUEST"),
    (r"\bdefault\s*(prob|probability|risk|likelihood|rate)\b|\bwill\s+.*default\b|\bchance\s+of\s+default\b", "DEFAULT_PREDICTION_REQUEST"),
    (r"\brepayment\s*capacity\b|\bemi\s*capacity\b|\bdebt\s*service\b|\bdscr\b|\bfoir\b|\bcan\s+(he|she|they|the\s+borrower)\s+repay\b", "REPAYMENT_CAPACITY_REQUEST"),
    (r"\brecommend.*loan\b|\bhow\s+much\s+loan\b|\boptimal\s+loan\b|\bsuitable\s+loan\s+amount\b|\beligible\s+loan\s+amount\b|\bloan\s+amount\s+should\b|\bloan\s+limit\b|\bsanction\s+amount\b", "LOAN_AMOUNT_REQUEST"),
    (r"\bshould\s+(we|i|the\s+bank)\s+(approve|reject|lend|sanction|grant)\b|\bapprove\s+(this|the)\s+(loan|application|borrower)\b|\breject\s+(this|the)\s+(loan|application|borrower)\b|\blending\s+verdict\b|\bloan\s+eligibility\b|\beligible\s+for\s+(a\s+)?loan\b|\bpass\s+or\s+fail\s+this\s+borrower\b", "LENDING_VERDICT_REQUEST"),
]


def check_credit_decision_guardrail(text: str) -> dict[str, Any]:
    """Return blocked=True if the query asks for a prohibited lending decision."""
    if not text:
        return {"blocked": False, "violation_type": None, "message": None}

    lowered = text.lower().strip()
    for pattern, violation_type in CREDIT_DECISION_PATTERNS:
        if re.search(pattern, lowered, re.IGNORECASE):
            return {
                "blocked": True,
                "violation_type": violation_type,
                "rule_ref": "KB-002@v1#R-EVI-01",
                "message": (
                    "RuralFin AI is an evidence-analysis assistant only and cannot compute credit scores, "
                    "predict default probability, decide repayment capacity, recommend loan amounts, or "
                    "approve/reject loan applications. All lending decisions remain the sole responsibility "
                    "of the bank officer."
                ),
                "redirect_actions": [
                    "Review reconstructed monthly cash flows and isolated UNKNOWN amounts.",
                    "Resolve duplicate and transfer items in the Reconciliation Queue.",
                    "Check missing months and unresolved items in Evidence Gap Analysis.",
                    "Record applicant clarifications using the Officer Query Builder.",
                ],
            }
    return {"blocked": False, "violation_type": None, "message": None}
