import React, { useEffect, useState } from "react";
import { Check, Edit3, Search, BookOpen } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { TransactionRecord } from "../types/domain";
import { CATEGORIES, categoryColorClass, formatINR, shortCategory, statusColorClass } from "../utils/format";

export const ClassificationPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, toast } = useApp();
  const [txns, setTxns] = useState<TransactionRecord[]>([]);
  const [categoryFilter, setCategoryFilter] = useState("");
  const [reviewFilter, setReviewFilter] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<TransactionRecord | null>(null);
  const [overrideCat, setOverrideCat] = useState("UNKNOWN");
  const [overrideReason, setOverrideReason] = useState("");

  useEffect(() => {
    if (!selectedBorrowerId) return;
    const p: Record<string, string> = {};
    if (categoryFilter) p.category = categoryFilter;
    if (reviewFilter) p.review_status = reviewFilter;
    if (search) p.search = search;
    api.listTransactions(selectedBorrowerId, p).then(setTxns).catch((e) => toast(e.message, "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, categoryFilter, reviewFilter, search, refreshKey]);

  const applyOverride = async (cat: string, reason: string, reviewStatus = "OVERRIDDEN") => {
    if (!selected) return;
    if (!reason.trim()) {
      toast("Please enter an override reason for the audit log.", "warning");
      return;
    }
    try {
      await api.overrideTransaction(selected.transaction_id, {
        category: cat,
        override_reason: reason,
        review_status: reviewStatus,
      });
      toast(`Updated ${selected.transaction_id} to ${shortCategory(cat)}. Cash flow recalculated.`, "success");
      setSelected(null);
      setOverrideReason("");
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-[#1B2430]">Transaction Classification Ledger</h1>
        <p className="text-sm text-slate-500">
          Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Eight mandatory categories with cited KB rationales. Purpose is never inferred from amount alone.
        </p>
      </div>

      {/* Category Filter Pills */}
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setCategoryFilter("")}
          className={`badge cursor-pointer px-3 py-1 ${categoryFilter === "" ? "bg-[#1E3A5F] text-white" : "bg-white border border-slate-300 text-slate-700"}`}
        >
          All Categories ({txns.length})
        </button>
        {CATEGORIES.map((c) => (
          <button
            key={c}
            onClick={() => setCategoryFilter(categoryFilter === c ? "" : c)}
            className={`badge cursor-pointer px-3 py-1 ${categoryFilter === c ? "bg-[#1E3A5F] text-white" : categoryColorClass(c)}`}
          >
            {shortCategory(c)}
          </button>
        ))}
      </div>

      <div className="card p-4 flex flex-wrap gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
          <input className="input pl-10" placeholder="Search ID, description, reference…" value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>
        <select className="input w-48" value={reviewFilter} onChange={(e) => setReviewFilter(e.target.value)}>
          <option value="">All Review States</option>
          <option value="PENDING_REVIEW">PENDING_REVIEW</option>
          <option value="AUTO_CLASSIFIED">AUTO_CLASSIFIED</option>
          <option value="CONFIRMED">CONFIRMED</option>
          <option value="OVERRIDDEN">OVERRIDDEN</option>
        </select>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className={`card overflow-hidden ${selected ? "xl:col-span-2" : "xl:col-span-3"}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 text-left uppercase text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-3 py-2.5">Txn ID / Date</th>
                  <th className="px-3 py-2.5">Original & Normalised</th>
                  <th className="px-3 py-2.5">Amount</th>
                  <th className="px-3 py-2.5">Category</th>
                  <th className="px-3 py-2.5">Conf</th>
                  <th className="px-3 py-2.5">Status</th>
                  <th className="px-3 py-2.5">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {txns.map((t) => (
                  <tr
                    key={t.transaction_id}
                    className={`hover:bg-slate-50 ${t.is_excluded_from_totals ? "opacity-60 bg-slate-50" : ""}`}
                  >
                    <td className="px-3 py-2.5">
                      <div className="font-mono font-semibold text-[#1E3A5F]">{t.transaction_id}</div>
                      <div className="text-slate-500">{t.txn_date || <span className="text-[#8A2C2C]">MISSING</span>}</div>
                    </td>
                    <td className="px-3 py-2.5 max-w-xs">
                      <div className="font-medium text-slate-900">{t.original_description}</div>
                      {t.normalised_description !== t.original_description && (
                        <div className="text-slate-500 italic">{t.normalised_description}</div>
                      )}
                      {t.citations?.length > 0 && (
                        <div className="flex flex-wrap gap-1 mt-1">
                          {t.citations.map((c) => (
                            <span key={c.citation} className="inline-flex items-center gap-1 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-mono text-slate-700">
                              <BookOpen className="w-2.5 h-2.5" /> {c.citation}
                            </span>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-2.5 font-semibold whitespace-nowrap">
                      <div className={t.direction === "OUTFLOW" ? "text-[#8A2C2C]" : "text-[#1E5C3A]"}>
                        {t.direction === "OUTFLOW" ? "−" : "+"}{formatINR(t.amount_decimal)}
                      </div>
                      {t.is_excluded_from_totals === 1 && (
                        <span className="text-[10px] text-[#7A5518] font-semibold">EXCLUDED DUP</span>
                      )}
                    </td>
                    <td className="px-3 py-2.5">
                      <span className={`badge ${categoryColorClass(t.category)}`}>{shortCategory(t.category)}</span>
                      {t.seasonality_tag && <div className="text-[10px] text-slate-500 mt-0.5">{t.seasonality_tag}</div>}
                    </td>
                    <td className="px-3 py-2.5 font-semibold">{Math.round(t.classification_confidence * 100)}%</td>
                    <td className="px-3 py-2.5"><span className={`badge ${statusColorClass(t.review_status)}`}>{t.review_status}</span></td>
                    <td className="px-3 py-2.5">
                      <button
                        onClick={() => { setSelected(t); setOverrideCat(t.category); setOverrideReason(""); }}
                        className="text-[#1E3A5F] hover:underline font-semibold flex items-center gap-1"
                      >
                        <Edit3 className="w-3 h-3" /> Review
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {selected && (
          <div className="card p-5 space-y-4 h-fit sticky top-20">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">Evidence & Officer Override</h3>
              <button onClick={() => setSelected(null)} className="text-xs text-slate-500 hover:text-slate-800">Close</button>
            </div>
            <div className="rounded-lg bg-slate-50 p-3 text-xs space-y-1">
              <div className="font-mono font-bold text-[#1E3A5F]">{selected.transaction_id}</div>
              <div className="text-slate-900 font-medium">{selected.original_description}</div>
              <div className="text-slate-600">Amount: <strong>{formatINR(selected.amount_decimal)}</strong> ({selected.direction})</div>
              <div className="text-slate-600">Source: {selected.source_ref} · Ref: {selected.reference_id || "—"}</div>
            </div>
            <div className="text-xs text-slate-700 bg-[#EEF2F7] border border-[#D3DCE8] rounded-lg p-3">
              <div className="font-semibold text-[#1E3A5F] mb-1">AI Evidence Rationale</div>
              {selected.classification_explanation}
            </div>
            <div>
              <label className="label">Assign Category</label>
              <select className="input" value={overrideCat} onChange={(e) => setOverrideCat(e.target.value)}>
                {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label className="label">Override / Confirmation Reason *</label>
              <textarea
                className="input h-20"
                placeholder="State evidence supporting your classification decision…"
                value={overrideReason}
                onChange={(e) => setOverrideReason(e.target.value)}
              />
            </div>
            <div className="flex flex-col gap-2">
              <button onClick={() => applyOverride(overrideCat, overrideReason || "Officer override", "OVERRIDDEN")} className="btn-primary">
                Save Override & Recalculate
              </button>
              <div className="grid grid-cols-2 gap-2">
                <button onClick={() => applyOverride(selected.category, overrideReason || "Confirmed against source evidence", "CONFIRMED")} className="btn-success text-xs">
                  <Check className="w-3.5 h-3.5" /> Confirm Current
                </button>
                <button onClick={() => applyOverride("UNKNOWN", overrideReason || "Marked UNKNOWN pending applicant clarification", "PENDING_REVIEW")} className="btn-secondary text-xs">
                  Mark UNKNOWN
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
