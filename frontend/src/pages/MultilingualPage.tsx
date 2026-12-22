import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { TransactionRecord } from "../types/domain";
import { formatINR } from "../utils/format";

export const MultilingualPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, toast } = useApp();
  const [txns, setTxns] = useState<TransactionRecord[]>([]);
  const [langFilter, setLangFilter] = useState("");
  const [editing, setEditing] = useState<{ id: string; desc: string } | null>(null);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    const params: Record<string, string> = {};
    if (langFilter) params.language = langFilter;
    api.listTransactions(selectedBorrowerId, params).then(setTxns).catch((e) => toast(e.message, "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, langFilter, refreshKey]);

  const saveCorrection = async (t: TransactionRecord) => {
    if (!editing) return;
    try {
      await api.overrideTransaction(t.transaction_id, {
        category: t.category,
        corrected_description: editing.desc,
        override_reason: "Officer multilingual translation/note correction",
        review_status: "CONFIRMED",
      });
      toast("Correction saved alongside original Telugu/English text.", "success");
      setEditing(null);
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">Multilingual Understanding Review</h1>
          <p className="text-sm text-slate-500">
            Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Telugu script, Romanised Telugu & English preserved verbatim.
          </p>
        </div>
        <select className="input w-48" value={langFilter} onChange={(e) => setLangFilter(e.target.value)}>
          <option value="">All Languages</option>
          <option value="te">Telugu (తెలుగు)</option>
          <option value="te-Latn">Romanised Telugu</option>
          <option value="mixed">Mixed (Telugu + EN)</option>
          <option value="en">English</option>
        </select>
      </div>

      <div className="card p-4 bg-[#EEF2F7] border-[#D3DCE8] text-xs text-[#1E3A5F]">
        Examples: <strong>"పాలు అమ్మిన డబ్బులు"</strong>, <strong>"Palu ammina dabbulu"</strong>, and <strong>"Milk sales payment"</strong> resolve to dairy/milk receipts while keeping the exact original string unaltered (KB-004@v1).
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5">Original Text (Preserved)</th>
                <th className="px-4 py-2.5">Detected Lang</th>
                <th className="px-4 py-2.5">Normalised English Meaning</th>
                <th className="px-4 py-2.5">Amount</th>
                <th className="px-4 py-2.5">Confidence</th>
                <th className="px-4 py-2.5">Officer Correction</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {txns.map((t) => (
                <tr key={t.transaction_id} className="hover:bg-slate-50 align-top">
                  <td className="px-4 py-3 font-medium text-slate-900">
                    <div>{t.original_description}</div>
                    <div className="text-[11px] font-mono text-slate-400 mt-0.5">{t.transaction_id} · {t.source_ref}</div>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`badge ${t.detected_language === "en" ? "bg-slate-100 text-slate-700" : "bg-[#EEF2F7] text-[#334155]"}`}>
                      {t.detected_language}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-slate-700">
                    <div>{t.normalised_description}</div>
                    {t.corrected_description && (
                      <div className="text-xs text-[#1E5C3A] mt-1">Officer Note: <strong>{t.corrected_description}</strong></div>
                    )}
                  </td>
                  <td className="px-4 py-3 font-semibold whitespace-nowrap">{formatINR(t.amount_decimal)}</td>
                  <td className="px-4 py-3">
                    <span className={`badge ${t.classification_confidence >= 0.75 ? "bg-[#EBF4EE] text-[#1E5C3A]" : "bg-[#F5EEDC] text-[#6E4D16]"}`}>
                      {Math.round(t.classification_confidence * 100)}%
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    {editing?.id === t.transaction_id ? (
                      <div className="space-y-1.5 min-w-[200px]">
                        <input className="input text-xs py-1" value={editing.desc} onChange={(e) => setEditing({ ...editing, desc: e.target.value })} />
                        <div className="flex gap-1.5">
                          <button onClick={() => saveCorrection(t)} className="btn-primary text-xs py-1 px-2">Save</button>
                          <button onClick={() => setEditing(null)} className="btn-secondary text-xs py-1 px-2">Cancel</button>
                        </div>
                      </div>
                    ) : (
                      <button
                        onClick={() => setEditing({ id: t.transaction_id, desc: t.corrected_description || t.normalised_description })}
                        className="text-xs font-semibold text-[#1E3A5F] hover:underline"
                      >
                        Edit / Clarify
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
