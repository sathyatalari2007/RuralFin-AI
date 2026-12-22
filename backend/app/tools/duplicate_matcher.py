"""Deterministic duplicate & own-account transfer detection (3 states, explainable scores).

States:
- EXACT_DUPLICATE
- PROBABLE_DUPLICATE
- UNCONFIRMED_REVIEW_REQUIRED

Weak matches are NEVER automatically removed or excluded from totals.
"""
from __future__ import annotations

import difflib
from datetime import datetime
from decimal import Decimal
from typing import Any

from app.tools.arithmetic import to_dec

ZERO = Decimal("0.00")


def _days_apart(d1: str | None, d2: str | None) -> int | None:
    if not d1 or not d2:
        return None
    try:
        a = datetime.strptime(d1[:10], "%Y-%m-%d")
        b = datetime.strptime(d2[:10], "%Y-%m-%d")
        return abs((a - b).days)
    except ValueError:
        return None


def _text_sim(a: str, b: str) -> float:
    a_clean = (a or "").lower().strip()
    b_clean = (b or "").lower().strip()
    if not a_clean or not b_clean:
        return 0.0
    return difflib.SequenceMatcher(None, a_clean, b_clean).ratio()


def detect_duplicates_and_transfers(
    transactions: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (duplicate_matches, transfer_matches)."""
    dups: list[dict[str, Any]] = []
    transfers: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()

    n = len(transactions)
    for i in range(n):
        t1 = transactions[i]
        a1 = to_dec(t1.get("amount_decimal"))
        d1 = t1.get("txn_date")
        r1 = (t1.get("reference_id") or "").strip().upper()
        desc1 = f"{t1.get('original_description', '')} {t1.get('normalised_description', '')}"

        # Own-account / family transfer candidates
        if (
            t1.get("category") == "FAMILY_OR_OWN_TRANSFER"
            or t1.get("is_own_account_hint")
            or any(k in desc1.lower() for k in ("self transfer", "own account", "internal transfer", "savings to current"))
        ):
            t_type = (
                "OWN_ACCOUNT_TRANSFER"
                if (t1.get("is_own_account_hint") or any(k in desc1.lower() for k in ("self", "own account", "internal")))
                else "FAMILY_SUPPORT"
            )
            transfers.append({
                "source_transaction_id": t1["transaction_id"],
                "counter_transaction_id": None,
                "transfer_type": t_type,
                "confidence": 0.90 if t_type == "OWN_ACCOUNT_TRANSFER" else 0.85,
                "reason": (
                    f"Transaction description/account hint indicates {t_type.replace('_', ' ').lower()}; "
                    "must not be counted as ordinary business revenue (KB-005@v1#R-CF-03)."
                ),
            })

        for j in range(i + 1, n):
            t2 = transactions[j]
            pair_key = tuple(sorted((t1["transaction_id"], t2["transaction_id"])))
            if pair_key in seen_pairs:
                continue

            # Only compare same direction (unless unknown)
            if (
                t1.get("direction") not in ("UNKNOWN", None)
                and t2.get("direction") not in ("UNKNOWN", None)
                and t1.get("direction") != t2.get("direction")
            ):
                # Check mirror own-account transfer pair
                a2 = to_dec(t2.get("amount_decimal"))
                days = _days_apart(d1, t2.get("txn_date"))
                if a1 > ZERO and a1 == a2 and days is not None and days <= 2:
                    d2_low = (t2.get("original_description") or "").lower()
                    if any(k in (desc1.lower() + " " + d2_low) for k in ("self", "own", "transfer", "khata", "account")):
                        seen_pairs.add(pair_key)
                        transfers.append({
                            "source_transaction_id": t1["transaction_id"],
                            "counter_transaction_id": t2["transaction_id"],
                            "transfer_type": "INTER_ACCOUNT_TRANSFER",
                            "confidence": 0.86,
                            "reason": (
                                f"Matching opposite-direction entries of INR {a1} within {days} day(s) "
                                "suggesting an inter-account transfer."
                            ),
                        })
                continue

            a2 = to_dec(t2.get("amount_decimal"))
            if a1 <= ZERO or a2 <= ZERO:
                continue

            r2 = (t2.get("reference_id") or "").strip().upper()
            days = _days_apart(d1, t2.get("txn_date"))
            cross_source = t1.get("document_id") != t2.get("document_id")
            sim_orig = _text_sim(t1.get("original_description", ""), t2.get("original_description", ""))
            sim_norm = _text_sim(t1.get("normalised_description", ""), t2.get("normalised_description", ""))
            desc_sim = max(sim_orig, sim_norm)
            ref_match = bool(r1 and r2 and r1 == r2)
            amount_eq = a1 == a2
            amount_diff = abs(a1 - a2)

            # 1. Exact duplicate: matching reference ID + exact amount (or exact amount + same date + cross-source + very high text similarity)
            if ref_match and amount_eq:
                seen_pairs.add(pair_key)
                dups.append({
                    "primary_transaction_id": t1["transaction_id"],
                    "candidate_transaction_id": t2["transaction_id"],
                    "match_state": "EXACT_DUPLICATE",
                    "match_kind": "REPEATED_UPI_REF" if "UPI" in r1 else "CROSS_SOURCE_DUPLICATE",
                    "similarity_score": 0.98 if (days is None or days <= 2) else 0.92,
                    "matching_reason": (
                        f"Identical reference ID ({r1}) and exact amount (INR {a1}) "
                        f"{'across different documents' if cross_source else 'within the same document'}"
                        f"{f' within {days} day(s)' if days is not None else ''}."
                    ),
                    "evidence": {
                        "ref_match": True,
                        "amount_equal": True,
                        "amount_diff": "0.00",
                        "days_apart": days,
                        "cross_source": cross_source,
                        "desc_similarity": round(desc_sim, 3),
                    },
                })
            elif amount_eq and cross_source and days is not None and days <= 1 and desc_sim >= 0.55:
                seen_pairs.add(pair_key)
                dups.append({
                    "primary_transaction_id": t1["transaction_id"],
                    "candidate_transaction_id": t2["transaction_id"],
                    "match_state": "PROBABLE_DUPLICATE",
                    "match_kind": "CROSS_SOURCE_DUPLICATE",
                    "similarity_score": round(min(0.89, 0.65 + desc_sim * 0.25), 3),
                    "matching_reason": (
                        f"Exact amount (INR {a1}) across two sources within {days} day(s) "
                        f"with description similarity {desc_sim:.2f} (reference missing or differed). Requires officer confirmation."
                    ),
                    "evidence": {
                        "ref_match": False,
                        "amount_equal": True,
                        "amount_diff": "0.00",
                        "days_apart": days,
                        "cross_source": True,
                        "desc_similarity": round(desc_sim, 3),
                    },
                })
            elif ref_match and not amount_eq:
                # Conflicting amount for same reference ID!
                seen_pairs.add(pair_key)
                dups.append({
                    "primary_transaction_id": t1["transaction_id"],
                    "candidate_transaction_id": t2["transaction_id"],
                    "match_state": "UNCONFIRMED_REVIEW_REQUIRED",
                    "match_kind": "REPEATED_UPI_REF",
                    "similarity_score": 0.72,
                    "matching_reason": (
                        f"Shared reference ID ({r1}) but conflicting amounts (INR {a1} vs INR {a2}, "
                        f"diff INR {amount_diff}). Retain for officer reconciliation."
                    ),
                    "evidence": {
                        "ref_match": True,
                        "amount_equal": False,
                        "amount_diff": str(amount_diff),
                        "days_apart": days,
                        "cross_source": cross_source,
                        "desc_similarity": round(desc_sim, 3),
                    },
                })
            elif amount_eq and cross_source and days is not None and days <= 3 and (
                ("milk" in desc1.lower() and "milk" in t2.get("normalised_description", "").lower())
                or ("dairy" in desc1.lower() and "dairy" in t2.get("normalised_description", "").lower())
                or ("palu" in desc1.lower() and "milk" in t2.get("normalised_description", "").lower())
                or ("milk" in desc1.lower() and "palu" in t2.get("original_description", "").lower())
                or desc_sim >= 0.45
            ):
                seen_pairs.add(pair_key)
                dups.append({
                    "primary_transaction_id": t1["transaction_id"],
                    "candidate_transaction_id": t2["transaction_id"],
                    "match_state": "PROBABLE_DUPLICATE",
                    "match_kind": "CROSS_SOURCE_DUPLICATE",
                    "similarity_score": round(min(0.85, 0.58 + desc_sim * 0.27), 3),
                    "matching_reason": (
                        f"Matching amount (INR {a1}) across two documents within {days} day(s) "
                        "for matching rural/dairy activity description. Never auto-removed; review required."
                    ),
                    "evidence": {
                        "ref_match": False,
                        "amount_equal": True,
                        "amount_diff": "0.00",
                        "days_apart": days,
                        "cross_source": True,
                        "desc_similarity": round(desc_sim, 3),
                    },
                })
            elif (
                cross_source
                and amount_eq
                and days is not None
                and days <= 7
                and desc_sim >= 0.35
            ):
                seen_pairs.add(pair_key)
                dups.append({
                    "primary_transaction_id": t1["transaction_id"],
                    "candidate_transaction_id": t2["transaction_id"],
                    "match_state": "UNCONFIRMED_REVIEW_REQUIRED",
                    "match_kind": "REPEATED_DESCRIPTION",
                    "similarity_score": round(0.45 + desc_sim * 0.25, 3),
                    "matching_reason": (
                        f"Same amount (INR {a1}) within {days} day(s) across sources with partial similarity "
                        f"({desc_sim:.2f}). Weak match retained for officer review."
                    ),
                    "evidence": {
                        "ref_match": False,
                        "amount_equal": True,
                        "amount_diff": "0.00",
                        "days_apart": days,
                        "cross_source": True,
                        "desc_similarity": round(desc_sim, 3),
                    },
                })

    # Split-instalment check: two entries within 2 days same counterparty summing to a third cross-source entry
    for k, target in enumerate(transactions):
        target_amt = to_dec(target.get("amount_decimal"))
        if target_amt <= ZERO:
            continue
        t_date = target.get("txn_date")
        for i in range(n):
            if i == k:
                continue
            for j in range(i + 1, n):
                if j == k:
                    continue
                x, y = transactions[i], transactions[j]
                if x.get("document_id") == target.get("document_id") and y.get("document_id") == target.get("document_id"):
                    continue
                if x.get("direction") != target.get("direction") or y.get("direction") != target.get("direction"):
                    continue
                dx = _days_apart(t_date, x.get("txn_date"))
                dy = _days_apart(t_date, y.get("txn_date"))
                if dx is None or dy is None or dx > 3 or dy > 3:
                    continue
                sx = to_dec(x.get("amount_decimal"))
                sy = to_dec(y.get("amount_decimal"))
                if sx > ZERO and sy > ZERO and sx + sy == target_amt:
                    if x.get("category") == target.get("category") and y.get("category") == target.get("category"):
                        key = tuple(sorted((target["transaction_id"], x["transaction_id"])))
                        if key not in seen_pairs:
                            seen_pairs.add(key)
                            dups.append({
                                "primary_transaction_id": target["transaction_id"],
                                "candidate_transaction_id": x["transaction_id"],
                                "match_state": "UNCONFIRMED_REVIEW_REQUIRED",
                                "match_kind": "SPLIT_INSTALMENT",
                                "similarity_score": 0.61,
                                "matching_reason": (
                                    f"Possible split instalment: {x['transaction_id']} (INR {sx}) + "
                                    f"{y['transaction_id']} (INR {sy}) = INR {target_amt} matching {target['transaction_id']}."
                                ),
                                "evidence": {
                                    "split_partner_id": y["transaction_id"],
                                    "sum_matches_target": True,
                                    "days_apart": max(dx, dy),
                                },
                            })

    return dups, transfers
