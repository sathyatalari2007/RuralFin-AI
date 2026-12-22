"""Deterministic exact-Decimal financial calculation, cash-flow & seasonality engine.

STRICT RULES:
- Uses Python Decimal ONLY (never float, never LLM arithmetic).
- Confirmed duplicates (is_excluded_from_totals=1) are NEVER counted twice.
- Own-account/family transfers, subsidies, loans and asset sales are kept separate from business revenue.
- UNKNOWN transactions are isolated in their own bucket.
- Missing months are explicitly reported as missing (never filled with estimates).
- Peak-season receipts are NEVER annualised as guaranteed monthly income.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.config import CATEGORIES

ZERO = Decimal("0.00")


def to_dec(value: Any) -> Decimal:
    if value is None or value == "":
        return ZERO
    if isinstance(value, Decimal):
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception:
        return ZERO


def fmt_dec(val: Decimal) -> str:
    return f"{val.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"


def month_range(start_date: str | None, end_date: str | None) -> list[str]:
    """Generate inclusive list of YYYY-MM keys between two dates."""
    if not start_date or not end_date:
        return []
    try:
        sy, sm = int(start_date[:4]), int(start_date[5:7])
        ey, em = int(end_date[:4]), int(end_date[5:7])
    except (ValueError, IndexError):
        return []
    if (sy, sm) > (ey, em):
        return []
    months: list[str] = []
    y, m = sy, sm
    while (y, m) <= (ey, em) and len(months) < 36:
        months.append(f"{y:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            y += 1
    return months


def _month_bucket() -> dict[str, Any]:
    return {
        "total_inflow": ZERO,
        "total_outflow": ZERO,
        "business_revenue": ZERO,
        "agri_livelihood": ZERO,
        "family_own_transfer": ZERO,
        "subsidy_benefit": ZERO,
        "loan_advance": ZERO,
        "asset_sale": ZERO,
        "expense_total": ZERO,
        "unknown_amount": ZERO,
        "transaction_count": 0,
        "excluded_dup_count": 0,
        "contributing_txn_ids": [],
    }


def compute_cashflow(
    transactions: list[dict[str, Any]],
    period_start: str | None = None,
    period_end: str | None = None,
    extra_include_ids: set[str] | None = None,
    extra_exclude_ids: set[str] | None = None,
) -> dict[str, Any]:
    """Compute exact monthly + aggregate cash-flow summary with full calculation trail."""
    extra_include_ids = extra_include_ids or set()
    extra_exclude_ids = extra_exclude_ids or set()

    # Determine date window
    txn_months = sorted({t["month_key"] for t in transactions if t.get("month_key")})
    eff_start = period_start or (f"{txn_months[0]}-01" if txn_months else None)
    eff_end = period_end or (f"{txn_months[-1]}-28" if txn_months else None)
    expected_months = month_range(eff_start, eff_end)
    all_month_keys = sorted(set(expected_months) | set(txn_months))

    monthly: dict[str, dict[str, Any]] = {mk: _month_bucket() for mk in all_month_keys}
    totals = _month_bucket()
    category_totals: dict[str, Decimal] = {c: ZERO for c in CATEGORIES}
    category_txn_ids: dict[str, list[str]] = {c: [] for c in CATEGORIES}
    undated_txn_ids: list[str] = []
    excluded_txn_ids: list[str] = []

    for txn in transactions:
        tid = txn["transaction_id"]
        mk = txn.get("month_key")
        if not mk:
            undated_txn_ids.append(tid)

        # Effective exclusion check (supports scenario toggles without mutating DB)
        is_excluded = bool(txn.get("is_excluded_from_totals", 0))
        if tid in extra_include_ids:
            is_excluded = False
        if tid in extra_exclude_ids:
            is_excluded = True

        # Period filter (only applies when caller explicitly passed start/end)
        if period_start and mk and mk < period_start[:7]:
            continue
        if period_end and mk and mk > period_end[:7]:
            continue

        bucket = monthly.get(mk) if mk in monthly else None
        if is_excluded:
            excluded_txn_ids.append(tid)
            totals["excluded_dup_count"] += 1
            if bucket is not None:
                bucket["excluded_dup_count"] += 1
            continue

        amt = to_dec(txn.get("amount_decimal"))
        cat = txn.get("category", "UNKNOWN")
        direction = txn.get("direction", "UNKNOWN")

        totals["transaction_count"] += 1
        totals["contributing_txn_ids"].append(tid)
        category_totals[cat] = category_totals.get(cat, ZERO) + amt
        category_txn_ids.setdefault(cat, []).append(tid)

        if bucket is not None:
            bucket["transaction_count"] += 1
            bucket["contributing_txn_ids"].append(tid)

        if cat == "EXPENSE" or direction == "OUTFLOW":
            if cat == "EXPENSE":
                totals["expense_total"] += amt
                if bucket is not None:
                    bucket["expense_total"] += amt
            totals["total_outflow"] += amt
            if bucket is not None:
                bucket["total_outflow"] += amt
        elif cat == "UNKNOWN":
            totals["unknown_amount"] += amt
            if bucket is not None:
                bucket["unknown_amount"] += amt
            if direction == "INFLOW":
                totals["total_inflow"] += amt
                if bucket is not None:
                    bucket["total_inflow"] += amt
        else:
            totals["total_inflow"] += amt
            if bucket is not None:
                bucket["total_inflow"] += amt
            field_map = {
                "BUSINESS_REVENUE": "business_revenue",
                "AGRICULTURE_OR_LIVELIHOOD_RECEIPT": "agri_livelihood",
                "FAMILY_OR_OWN_TRANSFER": "family_own_transfer",
                "SUBSIDY_OR_BENEFIT": "subsidy_benefit",
                "LOAN_OR_ADVANCE": "loan_advance",
                "ASSET_SALE": "asset_sale",
            }
            fk = field_map.get(cat)
            if fk:
                totals[fk] += amt
                if bucket is not None:
                    bucket[fk] += amt

    # Build monthly rows & detect missing months (never filled!)
    monthly_rows: list[dict[str, Any]] = []
    missing_months: list[str] = []
    covered_months: list[str] = []

    for mk in all_month_keys:
        if period_start and mk < period_start[:7]:
            continue
        if period_end and mk > period_end[:7]:
            continue
        b = monthly[mk]
        is_missing = b["transaction_count"] == 0
        if is_missing:
            missing_months.append(mk)
        else:
            covered_months.append(mk)
        net = b["total_inflow"] - b["total_outflow"]
        monthly_rows.append({
            "month_key": mk,
            "is_missing_month": is_missing,
            "total_inflow": fmt_dec(b["total_inflow"]),
            "total_outflow": fmt_dec(b["total_outflow"]),
            "net_observed_movement": fmt_dec(net),
            "business_revenue": fmt_dec(b["business_revenue"]),
            "agri_livelihood": fmt_dec(b["agri_livelihood"]),
            "family_own_transfer": fmt_dec(b["family_own_transfer"]),
            "subsidy_benefit": fmt_dec(b["subsidy_benefit"]),
            "loan_advance": fmt_dec(b["loan_advance"]),
            "asset_sale": fmt_dec(b["asset_sale"]),
            "expense_total": fmt_dec(b["expense_total"]),
            "unknown_amount": fmt_dec(b["unknown_amount"]),
            "transaction_count": b["transaction_count"],
            "excluded_dup_count": b["excluded_dup_count"],
            "contributing_txn_ids": b["contributing_txn_ids"],
        })

    net_observed = totals["total_inflow"] - totals["total_outflow"]
    non_business_inflows = (
        totals["family_own_transfer"]
        + totals["subsidy_benefit"]
        + totals["loan_advance"]
        + totals["asset_sale"]
    )
    operating_inflows = totals["business_revenue"] + totals["agri_livelihood"]

    # Strict exact reconciliation check:
    # sum(inflow categories + unknown inflows) - total_outflow == net_observed
    recon_sum = (
        totals["business_revenue"]
        + totals["agri_livelihood"]
        + totals["family_own_transfer"]
        + totals["subsidy_benefit"]
        + totals["loan_advance"]
        + totals["asset_sale"]
        + totals["unknown_amount"]
    )
    unknown_outflow_or_unassigned = sum(
        (
            to_dec(t.get("amount_decimal"))
            for t in transactions
            if t.get("category") == "UNKNOWN"
            and t.get("direction") != "INFLOW"
            and t["transaction_id"] not in set(excluded_txn_ids)
        ),
        ZERO,
    )
    expected_inflow_side = recon_sum - unknown_outflow_or_unassigned
    reconciled_exact = expected_inflow_side == totals["total_inflow"]

    return {
        "period_start": eff_start,
        "period_end": eff_end,
        "covered_months": covered_months,
        "missing_months": missing_months,
        "coverage_ratio": f"{len(covered_months)}/{len(covered_months) + len(missing_months)}" if (covered_months or missing_months) else "0/0",
        "totals": {
            "total_inflow": fmt_dec(totals["total_inflow"]),
            "total_outflow": fmt_dec(totals["total_outflow"]),
            "net_observed_movement": fmt_dec(net_observed),
            "operating_and_livelihood_inflow": fmt_dec(operating_inflows),
            "non_business_inflows": fmt_dec(non_business_inflows),
            "business_revenue": fmt_dec(totals["business_revenue"]),
            "agri_livelihood": fmt_dec(totals["agri_livelihood"]),
            "family_own_transfer": fmt_dec(totals["family_own_transfer"]),
            "subsidy_benefit": fmt_dec(totals["subsidy_benefit"]),
            "loan_advance": fmt_dec(totals["loan_advance"]),
            "asset_sale": fmt_dec(totals["asset_sale"]),
            "expense_total": fmt_dec(totals["expense_total"]),
            "unknown_amount": fmt_dec(totals["unknown_amount"]),
            "transaction_count": totals["transaction_count"],
            "excluded_dup_count": totals["excluded_dup_count"],
        },
        "category_breakdown": [
            {
                "category": cat,
                "amount": fmt_dec(category_totals[cat]),
                "transaction_count": len(category_txn_ids[cat]),
                "transaction_ids": category_txn_ids[cat],
            }
            for cat in CATEGORIES
        ],
        "monthly": monthly_rows,
        "reconciliation": {
            "status": "EXACT" if reconciled_exact else "MISMATCH",
            "inflow_minus_outflow": fmt_dec(net_observed),
            "category_inflow_sum": fmt_dec(expected_inflow_side),
            "total_inflow": fmt_dec(totals["total_inflow"]),
            "excluded_duplicate_ids": excluded_txn_ids,
            "undated_transaction_ids": undated_txn_ids,
            "calculation_method": "Python Decimal (exact two-decimal arithmetic, KB-005@v1#R-CF-01)",
            "disclaimer": "Net observed movement is NOT profit, surplus, or repayment capacity (KB-005@v1#R-CF-06).",
        },
    }


def compute_seasonality(
    transactions: list[dict[str, Any]],
    cashflow: dict[str, Any],
) -> dict[str, Any]:
    """Identify recurring, seasonal, and exceptional one-off patterns without annualising peaks."""
    active_txns = [t for t in transactions if not bool(t.get("is_excluded_from_totals", 0))]

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in active_txns:
        tag = t.get("seasonality_tag")
        cat = t.get("category")
        if tag == "RECURRING_DAIRY":
            groups["DAIRY"].append(t)
        elif tag == "SEASONAL_CROP":
            groups["CROP_CYCLE"].append(t)
        elif tag == "FESTIVAL_SEASON":
            groups["FESTIVAL"].append(t)
        elif tag == "RECURRING_BUSINESS" or cat == "BUSINESS_REVENUE":
            groups["BUSINESS_CYCLE"].append(t)
        elif cat == "ASSET_SALE":
            groups["ASSET_EVENT"].append(t)
        elif cat in {"FAMILY_OR_OWN_TRANSFER", "SUBSIDY_OR_BENEFIT", "LOAN_OR_ADVANCE"}:
            groups["NON_BUSINESS"].append(t)
        elif tag == "SEASONAL_LABOUR":
            groups["LABOUR"].append(t)

    patterns: list[dict[str, Any]] = []

    def _add(
        cat_key: str,
        items: list[dict[str, Any]],
        label: str,
        title: str,
        desc: str,
        caveat: str,
    ) -> None:
        if not items:
            return
        months = sorted({i["month_key"] for i in items if i.get("month_key")})
        total = sum((to_dec(i.get("amount_decimal")) for i in items), ZERO)
        patterns.append({
            "pattern_category": cat_key,
            "pattern_label": label,
            "title": title,
            "description": desc,
            "months": months,
            "total_amount": fmt_dec(total),
            "transaction_count": len(items),
            "transaction_ids": [i["transaction_id"] for i in items],
            "caveat": caveat,
        })

    if groups["DAIRY"]:
        m_count = len({t["month_key"] for t in groups["DAIRY"] if t.get("month_key")})
        lbl = "OBSERVED_RECURRING_PATTERN" if m_count >= 3 else "INSUFFICIENT_EVIDENCE"
        _add(
            "DAIRY",
            groups["DAIRY"],
            lbl,
            "Recurring Dairy / Milk Receipts",
            f"Observed {len(groups['DAIRY'])} documented milk/dairy receipt(s) across {m_count} month(s).",
            "Observed historical pattern only; not guaranteed future income.",
        )

    if groups["CROP_CYCLE"]:
        m_count = len({t["month_key"] for t in groups["CROP_CYCLE"] if t.get("month_key")})
        _add(
            "CROP_CYCLE",
            groups["CROP_CYCLE"],
            "POSSIBLE_SEASONAL_PATTERN",
            "Harvest / Crop-Season Proceeds",
            f"Observed {len(groups['CROP_CYCLE'])} crop/mandi receipt(s) concentrated in {m_count} month(s). Peak-season receipts are NOT annualised.",
            "Possible seasonal spike tied to crop cycle — do not annualise as recurring monthly income.",
        )

    if groups["BUSINESS_CYCLE"]:
        m_count = len({t["month_key"] for t in groups["BUSINESS_CYCLE"] if t.get("month_key")})
        lbl = "OBSERVED_RECURRING_PATTERN" if m_count >= 3 else "INSUFFICIENT_EVIDENCE"
        _add(
            "BUSINESS_CYCLE",
            groups["BUSINESS_CYCLE"],
            lbl,
            "Business / Enterprise Sales Activity",
            f"Observed {len(groups['BUSINESS_CYCLE'])} business revenue transaction(s) across {m_count} month(s).",
            "Reflects documented receipts only; missing months remain unestimated.",
        )

    if groups["FESTIVAL"]:
        _add(
            "FESTIVAL",
            groups["FESTIVAL"],
            "POSSIBLE_SEASONAL_PATTERN",
            "Festival / Local Market Receipts",
            f"Observed {len(groups['FESTIVAL'])} receipt(s noting festival/local fair demand.",
            "Possible seasonal demand spike — not recurring baseline income.",
        )

    if groups["LABOUR"]:
        _add(
            "CROP_CYCLE",
            groups["LABOUR"],
            "POSSIBLE_SEASONAL_PATTERN",
            "Agricultural Labour Receipts",
            f"Observed {len(groups['LABOUR'])} seasonal agricultural labour wage entries.",
            "Dependent on seasonal demand and weather; not guaranteed year-round.",
        )

    if groups["ASSET_EVENT"]:
        _add(
            "ASSET_EVENT",
            groups["ASSET_EVENT"],
            "EXCEPTIONAL_ONE_TIME_RECEIPT",
            "One-Time Asset Sale Proceeds",
            f"Observed {len(groups['ASSET_EVENT'])} capital/asset sale receipt(s). Separated from ordinary recurring income.",
            "Exceptional one-time receipt; must NOT be treated as recurring livelihood/business revenue.",
        )

    if groups["NON_BUSINESS"]:
        _add(
            "NON_BUSINESS",
            groups["NON_BUSINESS"],
            "EXCEPTIONAL_ONE_TIME_RECEIPT",
            "Non-Business Inflows (Transfers / Subsidies / Loans)",
            f"Observed {len(groups['NON_BUSINESS'])} non-business inflow(s) kept separate from operating income.",
            "Transfers, government benefits, and borrowed funds are excluded from operating revenue.",
        )

    return {
        "patterns": patterns,
        "monthly_series": cashflow["monthly"],
        "missing_months": cashflow["missing_months"],
        "covered_months": cashflow["covered_months"],
        "annualised_peak_income_computed": False,
        "missing_months_filled": False,
        "note": (
            "All seasonal conclusions are observed historical patterns or possible interpretations. "
            "RuralFin AI never annualises peak-season income or fills missing months with estimates (KB-005@v1#R-CF-05)."
        ),
    }


def compute_scenario_delta(
    baseline: dict[str, Any],
    scenario: dict[str, Any],
) -> dict[str, str]:
    keys = [
        "total_inflow",
        "total_outflow",
        "net_observed_movement",
        "business_revenue",
        "agri_livelihood",
        "family_own_transfer",
        "subsidy_benefit",
        "loan_advance",
        "asset_sale",
        "expense_total",
        "unknown_amount",
    ]
    return {
        k: fmt_dec(to_dec(scenario["totals"][k]) - to_dec(baseline["totals"][k]))
        for k in keys
    }
