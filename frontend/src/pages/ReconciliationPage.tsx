import React, { useEffect, useState } from "react";
import { GitCompareArrows, CheckCircle2, XCircle, HelpCircle } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { DuplicateMatch, TransferMatch } from "../types/domain";
import { formatINR, statusColorClass } from "../utils/format";

export const ReconciliationPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, toast } = useApp();
  const [dups, setDups] = useState<DuplicateMatch[]>([]);
  const [transfers, setTransfers] = useState<TransferMatch[]>([]);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.getReconciliation(selectedBorrowerId).then((res) => {
      setDups(res.duplicate_matches || []);
      setTransfers(res.transfer_matches || []);
    }).catch((e) => toast(e.message, "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, refreshKey]);

  const decideDup = async (matchId: string, decision: string) => {
    try {
      const res = await api.decideDuplicate(matchId, {
        officer_decision: decision,
        decision_note: `Officer marked ${decision} in reconciliation dashboard.`,
      });
      toast(`Updated duplicate match → ${decision}. Exact inflow now ${formatINR(res.cashflow_totals.total_inflow)}.`, "success");
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const decideTransfer = async (transferId: string, decision: string) => {
    try {
      await api.decideTransfer(transferId, {
        officer_decision: decision,
        decision_note: `Officer marked ${decision}.`,
      });
      toast(`Transfer updated → ${decision}.`, "success");
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-[#1B2430]">Duplicate & Transfer Reconciliation</h1>
        <p className="text-sm text-slate-500">
          Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Confirmed duplicates are counted once; weak matches are never auto-deleted.
        </p>
      </div>

      {/* Duplicates Section */}
      <div className="space-y-4">
        <h2 className="text-sm font-bold uppercase tracking-wide text-slate-600 flex items-center gap-2">
          <GitCompareArrows className="w-4 h-4 text-[#1E3A5F]" /> Duplicate Candidates ({dups.length})
        </h2>
        {dups.length === 0 ? (
          <div className="card p-6 text-sm text-slate-500">No duplicate candidates detected for {selectedBorrowerId}.</div>
        ) : (
          dups.map((dm) => (
            <div key={dm.match_id} className="card p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className={`badge ${statusColorClass(dm.match_state)}`}>{dm.match_state}</span>
                  <span className="badge bg-slate-100 text-slate-700">{dm.match_kind}</span>
                  <span className="text-xs font-semibold text-slate-600">Score: {(dm.similarity_score * 100).toFixed(0)}%</span>
                </div>
                <span className={`badge ${statusColorClass(dm.officer_decision)}`}>Decision: {dm.officer_decision}</span>
              </div>

              <div className="text-xs text-slate-700 bg-[#FAF6EE] border border-[#E8DAC0] rounded-lg p-3">
                <strong>Matching Reason:</strong> {dm.matching_reason}
              </div>

              {/* Side by side comparison */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {[{ label: "Primary Entry (Retained in Totals)", t: dm.primary_txn }, { label: "Candidate Entry", t: dm.candidate_txn }].map(({ label, t }) => (
                  <div key={label} className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs space-y-1">
                    <div className="text-[10px] font-bold uppercase text-slate-500">{label}</div>
                    {t ? (
                      <>
                        <div className="font-mono font-bold text-[#1E3A5F]">{t.transaction_id} · {t.source_ref}</div>
                        <div className="text-sm font-bold text-slate-900">{formatINR(t.amount_decimal)}</div>
                        <div className="text-slate-800">{t.original_description}</div>
                        <div className="text-slate-500">Date: {t.txn_date || "MISSING"} · Ref: {t.reference_id || "—"}</div>
                        <div className="text-slate-500">Doc: {t.document_id}</div>
                      </>
                    ) : <div>Unavailable</div>}
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap gap-2">
                <button onClick={() => decideDup(dm.match_id, "CONFIRMED_DUPLICATE")} className="btn-danger text-xs">
                  <CheckCircle2 className="w-3.5 h-3.5" /> Confirm Duplicate (Count Once)
                </button>
                <button onClick={() => decideDup(dm.match_id, "SEPARATE_TRANSACTIONS")} className="btn-success text-xs">
                  <XCircle className="w-3.5 h-3.5" /> Mark Separate Transactions
                </button>
                <button onClick={() => decideDup(dm.match_id, "KEEP_FOR_REVIEW")} className="btn-secondary text-xs">
                  <HelpCircle className="w-3.5 h-3.5" /> Keep for Review
                </button>
                <button onClick={() => decideDup(dm.match_id, "REJECTED_MATCH")} className="btn-secondary text-xs">
                  Reject Proposed Match
                </button>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Transfers Section */}
      <div className="space-y-4">
        <h2 className="text-sm font-bold uppercase tracking-wide text-slate-600">
          Own-Account & Family Transfer Candidates ({transfers.length})
        </h2>
        {transfers.length === 0 ? (
          <div className="card p-6 text-sm text-slate-500">No own-account or family transfer candidates found.</div>
        ) : (
          transfers.map((tr) => (
            <div key={tr.transfer_id} className="card p-4 flex flex-wrap items-center justify-between gap-4">
              <div className="text-xs space-y-1 max-w-2xl">
                <div className="flex items-center gap-2">
                  <span className="badge bg-[#F1F3F6] text-[#475569]">{tr.transfer_type}</span>
                  <span className={`badge ${statusColorClass(tr.officer_decision)}`}>{tr.officer_decision}</span>
                </div>
                <div className="font-medium text-slate-900">
                  {tr.source_txn ? `${tr.source_txn.transaction_id} · ${formatINR(tr.source_txn.amount_decimal)} — ${tr.source_txn.original_description}` : tr.source_transaction_id}
                </div>
                <div className="text-slate-600">{tr.reason}</div>
              </div>
              <div className="flex gap-2">
                <button onClick={() => decideTransfer(tr.transfer_id, "CONFIRMED_TRANSFER")} className="btn-primary text-xs">Confirm Own/Family Transfer</button>
                <button onClick={() => decideTransfer(tr.transfer_id, "KEEP_FOR_REVIEW")} className="btn-secondary text-xs">Review Later</button>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
