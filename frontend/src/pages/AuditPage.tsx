import React, { useEffect, useState } from "react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { AuditLog } from "../types/domain";

export const AuditPage: React.FC = () => {
  const { selectedBorrowerId, refreshKey } = useApp();
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [scope, setScope] = useState<"borrower" | "all">("borrower");

  useEffect(() => {
    api.listAudit(scope === "borrower" ? selectedBorrowerId : undefined).then(setLogs);
  }, [selectedBorrowerId, scope, refreshKey]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">Explainability & Audit Trail</h1>
          <p className="text-sm text-slate-500">Chronological provenance log. Stores user-facing rationales and events only — never private model chain-of-thought.</p>
        </div>
        <select className="input w-48" value={scope} onChange={(e) => setScope(e.target.value as any)}>
          <option value="borrower">Active Borrower ({selectedBorrowerId})</option>
          <option value="all">All System Events</option>
        </select>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-left uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5">Timestamp</th>
                <th className="px-4 py-2.5">Borrower</th>
                <th className="px-4 py-2.5">Event Type</th>
                <th className="px-4 py-2.5">Actor</th>
                <th className="px-4 py-2.5">Action Summary</th>
                <th className="px-4 py-2.5">Source Ref</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {logs.map((a) => (
                <tr key={a.audit_id} className="hover:bg-slate-50">
                  <td className="px-4 py-2 font-mono text-slate-500 whitespace-nowrap">{a.created_at}</td>
                  <td className="px-4 py-2 font-mono font-semibold text-[#1E3A5F]">{a.borrower_id || "GLOBAL"}</td>
                  <td className="px-4 py-2">
                    <span className={`badge ${a.event_type === "GUARDRAIL_REFUSAL" ? "bg-[#F5E4E4] text-[#7A2626]" : "bg-slate-100 text-slate-700"}`}>
                      {a.event_type}
                    </span>
                  </td>
                  <td className="px-4 py-2 font-medium text-slate-800">{a.actor}</td>
                  <td className="px-4 py-2 text-slate-700">{a.action_summary}</td>
                  <td className="px-4 py-2 font-mono text-slate-500">{a.source_ref || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
