---
doc_code: KB-005
version: v1
title: Cash Flow, Seasonality and Reconciliation Procedures
status: ACTIVE
effective_date: 2026-01-15
superseded_by: null
simulated: true
---

# KB-005 v1 — Cash Flow, Seasonality & Reconciliation Procedures

> **SIMULATED FICTIONAL POLICY — Deterministic Calculation & Reconciliation Standard.**

## R-CF-01: Deterministic Exact Arithmetic
All totals, monthly aggregates, category totals, reconciliation checks, and scenario deltas must be calculated using deterministic exact decimal arithmetic (`Decimal`), never by an LLM.

## R-CF-02: Duplicate Classification States
Duplicate candidates must use three states: `EXACT_DUPLICATE`, `PROBABLE_DUPLICATE`, or `UNCONFIRMED_REVIEW_REQUIRED`. Confirmed duplicates are counted once; probable/unconfirmed matches remain in the review queue and are never auto-deleted.

## R-CF-03: Own-Account Transfers & Non-Business Inflows
Own-account transfers, family support, government subsidies, loan disbursements, and asset sales must never be merged into ordinary business revenue. Display them in dedicated summary buckets.

## R-CF-04: Isolate UNKNOWN Transactions
UNKNOWN entries remain visible in a dedicated bucket separate from verified revenue, livelihood receipts, and expenses so officers can immediately see the magnitude of unexplained movement.

## R-CF-05: Seasonality Without Annualisation
Tag recurring dairy/shop receipts separately from harvest-season, festival, or one-time inflows. Never annualise peak-season receipts as guaranteed recurring monthly income, and never fill missing months with estimates.

## R-CF-06: Net Observed Movement Label
Net observed cash movement equals total reconciled observed inflows minus total reconciled observed outflows. Never label it as profit, surplus for loan servicing, or repayment capacity.

## R-CF-07: Unverified Scenarios
Officer what-if comparisons toggling disputed entries must always display the banner `UNVERIFIED SCENARIO – NOT A CONFIRMED FINANCIAL FACT` and never mutate original source records.
