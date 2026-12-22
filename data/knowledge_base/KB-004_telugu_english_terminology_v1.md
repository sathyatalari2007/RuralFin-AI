---
doc_code: KB-004
version: v1
title: Telugu-English Rural Financial Terminology
status: ACTIVE
effective_date: 2026-01-15
superseded_by: null
simulated: true
---

# KB-004 v1 — Telugu–English Rural Financial Terminology

> **SIMULATED FICTIONAL POLICY — Multilingual Glossary Reference.**

## R-TEL-01: Dairy & Livestock Receipts
Terms such as `పాలు అమ్మిన డబ్బులు`, `పాలు బిల్లు`, `palu ammina dabbulu`, `palu dabbulu`, `paalu bill`, `milk society payment`, and `dairy settlement` generally indicate `AGRICULTURE_OR_LIVELIHOOD_RECEIPT` (recurring dairy pattern).

## R-TEL-02: Crop & Agricultural Proceeds
Terms such as `పంట డబ్బులు`, `ధాన్యం అమ్మకం`, `panta dabbulu`, `dhanyam ammakam`, `mirchi sale`, `patti/cotton mandi`, and `harvest sale` indicate `AGRICULTURE_OR_LIVELIHOOD_RECEIPT` (seasonal crop pattern).

## R-TEL-03: Agricultural & Business Expenses
Terms such as `ఎరువులు కొన్నాను`, `విత్తనాలు`, `పశువుల మేత`, `eravulu konnanu`, `vittanalu`, `pashuvula meta`, `diesel`, `kuli dabbulu`, `rent`, and `stock purchase` indicate `EXPENSE`.

## R-TEL-04: Family Support & Own Transfers
Terms such as `అమ్మ పంపింది`, `నాన్న పంపారు`, `నా వేరే ఖాతా`, `amma pampindi`, `brother transfer`, `self transfer`, `own account`, and `intiki pampina dabbulu` indicate `FAMILY_OR_OWN_TRANSFER`.

## R-TEL-05: Subsidies, Loans & Asset Sales
`ప్రభుత్వ సబ్సిడీ` / `rythu benefit` / `DBT` map to `SUBSIDY_OR_BENEFIT`; `అప్పు తీసుకున్నాను` / `SHG loan` / `advance` map to `LOAN_OR_ADVANCE`; `ట్రాక్టర్ అమ్మకం` / `tractor ammakam` / `sold old bike` map to `ASSET_SALE`.

## R-TEL-06: Preserve Uncertainty on Ambiguous Notes
If a Telugu or Romanised note is partial, illegible, or lacks purpose (e.g., `డబ్బులు వచ్చాయి` / `dabbulu vachayi` / `cash received`), retain the original text, mark confidence low, and assign `UNKNOWN` pending clarification.
