import React, { useEffect, useState } from "react";
import { AlertTriangle } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { EvidenceGap } from "../types/domain";
import { statusColorClass } from "../utils/format";

export const GapsPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, toast } = useApp();
  const [gaps, setGaps] = useState<EvidenceGap[]>([]);
  const [severityFilter, setSeverityFilter] = useState("");
  const [noteMap, setNoteMap] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.listGaps(selectedBorrowerId).then(setGaps).catch((e) => toast(e.message, "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, refreshKey]);

  const filtered = gaps.filter((g) => !severityFilter || g.severity === severityFilter);

  const updateGap = async (g: EvidenceGap, review_status: string) => {
    try {
      await api.resolveGap(g.gap_id, {
        review_status,
        officer_remarks: noteMap[g.gap_id] || `Officer updated status to ${review_status}.`,
      });
      toast(`Gap ${g.gap_id} → ${review_status}`, "success");
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">Evidence Quality & Gap Analysis</h1>
          <p className="text-sm text-slate-500">
            Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Unresolved exceptions remain open until officer action.
          </p>
        </div>
        <select className="input w-44" value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
          <option value="">All Severities</option>
          <option value="HIGH">HIGH</option>
          <option value="MEDIUM">MEDIUM</option>
          <option value="LOW">LOW</option>
        </select>
      </div>

      <div className="space-y-3">
        {filtered.map((g) => (
          <div key={g.gap_id} className="card p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <AlertTriangle className={`w-4 h-4 ${g.severity === "HIGH" ? "text-[#8A2C2C]" : "text-[#7A5518]"}`} />
                <span className="font-mono text-xs text-slate-500">{g.gap_id}</span>
                <span className={`badge ${statusColorClass(g.severity)}`}>{g.severity}</span>
                <span className="text-xs font-bold text-slate-900">{g.gap_type}</span>
              </div>
              <span className={`badge ${statusColorClass(g.review_status)}`}>{g.review_status}</span>
            </div>
            <p className="text-sm text-slate-800">{g.description}</p>
            <div className="text-xs text-slate-600 bg-slate-50 rounded p-2">
              <strong>Suggested Clarification:</strong> {g.suggested_clarification}
              {g.month_key && <span className="ml-3 font-mono">Month: {g.month_key}</span>}
              {g.transaction_id && <span className="ml-3 font-mono">Txn: {g.transaction_id}</span>}
              {g.document_id && <span className="ml-3 font-mono">Doc: {g.document_id}</span>}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                className="input flex-1 min-w-[200px] text-xs py-1.5"
                placeholder="Officer remarks…"
                value={noteMap[g.gap_id] ?? g.officer_remarks ?? ""}
                onChange={(e) => setNoteMap((m) => ({ ...m, [g.gap_id]: e.target.value }))}
              />
              <button onClick={() => updateGap(g, "REVIEWED")} className="btn-secondary text-xs py-1.5">Mark Reviewed</button>
              <button onClick={() => updateGap(g, "CLARIFICATION_REQUESTED")} className="btn-secondary text-xs py-1.5">Request Clarification</button>
              <button onClick={() => updateGap(g, "RESOLVED")} className="btn-success text-xs py-1.5">Resolve</button>
              <button onClick={() => updateGap(g, "KEPT_UNRESOLVED")} className="btn-secondary text-xs py-1.5">Keep Unresolved</button>
            </div>
          </div>
        ))}
        {filtered.length === 0 && <div className="card p-8 text-center text-slate-500">No evidence gaps matching filter.</div>}
      </div>
    </div>
  );
};
