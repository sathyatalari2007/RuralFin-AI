import React, { useEffect, useState } from "react";
import { GitCompareArrows, CheckCircle2, XCircle, HelpCircle, History, ChevronDown, ChevronUp } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { CashflowTotals, DuplicateMatch, TransferMatch } from "../types/domain";
import { formatINR, statusColorClass } from "../utils/format";

const ACTIVE_DECISIONS = new Set(["PENDING", "KEEP_FOR_REVIEW"]);

export const ReconciliationPage: React.FC = () => {
  const { member, selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, toast } = useApp();
  const [dups, setDups] = useState<DuplicateMatch[]>([]);
  const [transfers, setTransfers] = useState<TransferMatch[]>([]);
  const [totals, setTotals] = useState<CashflowTotals | null>(null);
  const [excludedAmount, setExcludedAmount] = useState("0.00");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [showResolved, setShowResolved] = useState(false);

  const load = () => {
    if (!selectedBorrowerId) return;
    api
      .getReconciliation(selectedBorrowerId)
      .then((res) => {
        setDups(res.duplicate_matches || []);
        setTransfers(res.transfer_matches || []);
        setTotals(res.cashflow_totals || null);
        setExcludedAmount(res.excluded_amount || "0.00");
      })
      .catch((e) => toast(e.message, "error"));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, refreshKey]);

  const activeDups = dups.filter((d) => ACTIVE_DECISIONS.has(d.officer_decision));
  const resolvedDups = dups.filter((d) => !ACTIVE_DECISIONS.has(d.officer_decision));
  const activeTransfers = transfers.filter((t) => ACTIVE_DECISIONS.has(t.officer_decision));
  const resolvedTransfers = transfers.filter((t) => !ACTIVE_DECISIONS.has(t.officer_decision));

  const decideDup = async (dm: DuplicateMatch, decision: string) => {
    setBusyId(dm.match_id);
    try {
      const res = await api.decideDuplicate(dm.match_id, {
        officer_decision: decision,
        decision_note: `Officer marked ${decision} in reconciliation queue.`,
        decided_by: member?.member_id || "Bank Officer",
      });
      setTotals(res.cashflow_totals);
      if (decision !== "KEEP_FOR_REVIEW") {
        setDups((prev) => prev.map((x) => (x.match_id === dm.match_id ? { ...x, officer_decision: decision } : x)));
      }
      const amt = dm.candidate_txn?.amount_decimal ? formatINR(dm.candidate_txn.amount_decimal) : "";
      if (decision === "CONFIRMED_DUPLICATE") {
        toast(`Confirmed duplicate (${amt} excluded). Total inflow updated to ${formatINR(res.cashflow_totals.total_inflow)}.`, "success");
      } else if (decision === "SEPARATE_TRANSACTIONS") {
        toast(`Marked as separate transactions (${amt} retained in totals). Total inflow: ${formatINR(res.cashflow_totals.total_inflow)}.`, "success");
      } else {
        toast(`Updated match → ${decision}. Total inflow: ${formatINR(res.cashflow_totals.total_inflow)}.`, "info");
      }
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusyId(null);
    }
  };

  const decideTransfer = async (tr: TransferMatch, decision: string) => {
    setBusyId(tr.transfer_id);
    try {
      const res = await api.decideTransfer(tr.transfer_id, {
        officer_decision: decision,
        decision_note: `Officer marked ${decision}.`,
        decided_by: member?.member_id || "Bank Officer",
      });
      if (res.cashflow_totals) setTotals(res.cashflow_totals);
      if (decision !== "KEEP_FOR_REVIEW") {
        setTransfers((prev) => prev.map((x) => (x.transfer_id === tr.transfer_id ? { ...x, officer_decision: decision } : x)));
      }
      toast(`Transfer updated → ${decision}.`, "success");
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-[#1B2430]">Duplicate &amp; Transfer Reconciliation</h1>
        <p className="text-xs text-[#5B6472] mt-0.5">
          Active file: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Confirmed duplicates are excluded from totals (counted once); resolved items leave this queue automatically.
        </p>
      </div>

      {/* Live Consolidated Totals Bar */}
      {totals && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <div className="card p-3.5">
            <div className="text-[11px] text-[#5B6472]">Observed Inflow</div>
            <div className="text-lg font-bold text-[#1B2430] tabular-nums mt-0.5">{formatINR(totals.total_inflow)}</div>
          </div>
          <div className="card p-3.5">
            <div className="text-[11px] text-[#5B6472]">Observed Outflow</div>
            <div className="text-lg font-bold text-[#8A2C2C] tabular-nums mt-0.5">{formatINR(totals.total_outflow)}</div>
          </div>
          <div className="card p-3.5">
            <div className="text-[11px] text-[#5B6472]">Net Observed Movement</div>
            <div className="text-lg font-bold text-[#1E3A5F] tabular-nums mt-0.5">{formatINR(totals.net_observed_movement)}</div>
          </div>
          <div className="card p-3.5">
            <div className="text-[11px] text-[#5B6472]">Excluded Duplicates ({totals.excluded_dup_count})</div>
            <div className="text-lg font-bold text-[#7A5518] tabular-nums mt-0.5">{formatINR(excludedAmount)}</div>
          </div>
          <div className="card p-3.5">
            <div className="text-[11px] text-[#5B6472]">Pending Queue</div>
            <div className="text-lg font-bold text-[#1B2430] tabular-nums mt-0.5">
              {activeDups.length + activeTransfers.length} item(s)
            </div>
          </div>
        </div>
      )}

      {/* Active Duplicate Candidates Queue */}
      <div className="space-y-3">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5B6472] flex items-center gap-2">
          <GitCompareArrows className="w-4 h-4 text-[#1E3A5F]" /> Pending Duplicate Candidates ({activeDups.length})
        </h2>

        {activeDups.length === 0 ? (
          <div className="card p-6 text-xs text-[#5B6472] flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-[#1E5C3A]" />
            No pending duplicate candidates remaining for {selectedBorrowerId}.
          </div>
        ) : (
          activeDups.map((dm) => {
            const isBusy = busyId === dm.match_id;
            return (
              <div key={dm.match_id} className="card p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className={`badge ${statusColorClass(dm.match_state)}`}>{dm.match_state}</span>
                    <span className="badge bg-[#F3F4F6] text-[#4B5563]">{dm.match_kind}</span>
                    <span className="text-xs font-semibold text-[#4B5563]">
                      Match Score: {(dm.similarity_score * 100).toFixed(0)}%
                    </span>
                  </div>
                  <span className={`badge ${statusColorClass(dm.officer_decision)}`}>{dm.officer_decision}</span>
                </div>

                <div className="text-xs text-[#5E4111] bg-[#FAF6EE] border border-[#E8DAC0] rounded-md p-3">
                  <strong>Matching Reason:</strong> {dm.matching_reason}
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {[
                    { label: "Primary Entry (Retained)", t: dm.primary_txn },
                    { label: "Candidate Entry", t: dm.candidate_txn },
                  ].map(({ label, t }) => (
                    <div key={label} className="rounded-md border border-[#E1E4E8] bg-[#F9FAFB] p-3.5 text-xs space-y-1">
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-[#5B6472]">{label}</div>
                      {t ? (
                        <>
                          <div className="font-mono font-semibold text-[#1E3A5F]">
                            {t.transaction_id} · {t.source_ref}
                          </div>
                          <div className="text-sm font-bold text-[#1B2430] tabular-nums">
                            {formatINR(t.amount_decimal)}
                          </div>
                          <div className="text-[#344054]">{t.original_description}</div>
                          <div className="text-[#5B6472]">
                            Date: {t.txn_date || "MISSING"} · Ref: {t.reference_id || "—"} · Doc: {t.document_id}
                          </div>
                        </>
                      ) : (
                        <div>Unavailable</div>
                      )}
                    </div>
                  ))}
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    disabled={isBusy}
                    onClick={() => decideDup(dm, "CONFIRMED_DUPLICATE")}
                    className="btn-danger"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" /> Confirm Duplicate (Exclude Once)
                  </button>
                  <button
                    disabled={isBusy}
                    onClick={() => decideDup(dm, "SEPARATE_TRANSACTIONS")}
                    className="btn-success"
                  >
                    <XCircle className="w-3.5 h-3.5" /> Mark Separate Transactions
                  </button>
                  <button
                    disabled={isBusy}
                    onClick={() => decideDup(dm, "KEEP_FOR_REVIEW")}
                    className="btn-secondary"
                  >
                    <HelpCircle className="w-3.5 h-3.5" /> Keep for Review
                  </button>
                  <button
                    disabled={isBusy}
                    onClick={() => decideDup(dm, "REJECTED_MATCH")}
                    className="btn-secondary"
                  >
                    Reject Match
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Active Own-Account / Family Transfers Queue */}
      <div className="space-y-3">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-[#5B6472]">
          Pending Own-Account &amp; Family Transfers ({activeTransfers.length})
        </h2>
        {activeTransfers.length === 0 ? (
          <div className="card p-5 text-xs text-[#5B6472] flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-[#1E5C3A]" />
            No pending transfer items remaining for {selectedBorrowerId}.
          </div>
        ) : (
          activeTransfers.map((tr) => {
            const isBusy = busyId === tr.transfer_id;
            return (
              <div key={tr.transfer_id} className="card p-4 flex flex-wrap items-center justify-between gap-4">
                <div className="text-xs space-y-1 max-w-2xl">
                  <div className="flex items-center gap-2">
                    <span className="badge bg-[#F1F3F6] text-[#475569]">{tr.transfer_type}</span>
                    <span className={`badge ${statusColorClass(tr.officer_decision)}`}>{tr.officer_decision}</span>
                  </div>
                  <div className="font-medium text-[#1B2430]">
                    {tr.source_txn
                      ? `${tr.source_txn.transaction_id} · ${formatINR(tr.source_txn.amount_decimal)} — ${tr.source_txn.original_description}`
                      : tr.source_transaction_id}
                  </div>
                  <div className="text-[#5B6472]">{tr.reason}</div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button disabled={isBusy} onClick={() => decideTransfer(tr, "CONFIRMED_TRANSFER")} className="btn-primary">
                    Confirm Own / Family Transfer
                  </button>
                  <button disabled={isBusy} onClick={() => decideTransfer(tr, "NOT_TRANSFER")} className="btn-secondary">
                    Not a Transfer
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Collapsible Resolved History (Allows Reversing Decisions Anytime) */}
      {(resolvedDups.length > 0 || resolvedTransfers.length > 0) && (
        <div className="card overflow-hidden">
          <button
            onClick={() => setShowResolved((v) => !v)}
            className="w-full px-5 py-3 bg-[#F9FAFB] flex items-center justify-between text-xs font-semibold text-[#344054] hover:bg-[#F1F3F6]"
          >
            <span className="flex items-center gap-2">
              <History className="w-4 h-4 text-[#5B6472]" />
              Resolved Reconciliation History ({resolvedDups.length + resolvedTransfers.length})
            </span>
            {showResolved ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
          </button>
          {showResolved && (
            <div className="divide-y divide-[#EFF1F4] text-xs">
              {resolvedDups.map((dm) => (
                <div key={dm.match_id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <span className="font-mono font-semibold text-[#1E3A5F] mr-2">
                      {dm.primary_transaction_id} ↔ {dm.candidate_transaction_id}
                    </span>
                    <span className="text-[#344054] mr-2">
                      {dm.candidate_txn ? formatINR(dm.candidate_txn.amount_decimal) : ""}
                    </span>
                    <span className={`badge ${statusColorClass(dm.officer_decision)}`}>{dm.officer_decision}</span>
                  </div>
                  <div className="flex gap-2">
                    {dm.officer_decision === "CONFIRMED_DUPLICATE" ? (
                      <button
                        disabled={busyId === dm.match_id}
                        onClick={() => decideDup(dm, "SEPARATE_TRANSACTIONS")}
                        className="btn-secondary py-1 text-[11px]"
                      >
                        Change to Separate (Restore Amount)
                      </button>
                    ) : (
                      <button
                        disabled={busyId === dm.match_id}
                        onClick={() => decideDup(dm, "CONFIRMED_DUPLICATE")}
                        className="btn-secondary py-1 text-[11px]"
                      >
                        Mark Duplicate (Exclude Amount)
                      </button>
                    )}
                  </div>
                </div>
              ))}
              {resolvedTransfers.map((tr) => (
                <div key={tr.transfer_id} className="px-5 py-3 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <span className="font-mono font-semibold text-[#1E3A5F] mr-2">{tr.source_transaction_id}</span>
                    <span className={`badge ${statusColorClass(tr.officer_decision)}`}>{tr.officer_decision}</span>
                  </div>
                  <button
                    disabled={busyId === tr.transfer_id}
                    onClick={() => decideTransfer(tr, "KEEP_FOR_REVIEW")}
                    className="btn-secondary py-1 text-[11px]"
                  >
                    Reopen
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
