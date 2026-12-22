import React, { useEffect, useState } from "react";
import { Building2, CheckCircle2, FileDown } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { BusinessProfile } from "../types/domain";
import { formatINR, statusColorClass } from "../utils/format";

export const ProfilePage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, setActivePage, toast } = useApp();
  const [profile, setProfile] = useState<BusinessProfile | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [officerName, setOfficerName] = useState("Bank Officer");
  const [remarks, setRemarks] = useState("");
  const [ack, setAck] = useState(false);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.getProfile(selectedBorrowerId).then(setProfile).catch((e) => toast(e.message, "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, refreshKey]);

  const confirmProfile = async () => {
    try {
      await api.confirmBorrower(selectedBorrowerId, {
        officer_name: officerName,
        acknowledge_open_items: ack,
        remarks,
      });
      toast(`Profile ${selectedBorrowerId} confirmed by ${officerName}.`, "success");
      setConfirmOpen(false);
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  if (!profile) return <div className="p-8 text-slate-500">Loading activity profile…</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">Business Activity Profile</h1>
          <p className="text-sm text-slate-500">
            Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Evidence-backed profile only; no invented customers or operations.
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => setActivePage("reports")} className="btn-secondary">
            <FileDown className="w-4 h-4" /> Reports
          </button>
          <button onClick={() => setConfirmOpen(true)} className="btn-success">
            <CheckCircle2 className="w-4 h-4" /> Officer Confirm Profile
          </button>
        </div>
      </div>

      {/* Narrative Summary */}
      <div className="card p-5 border-l-4 border-l-[#1E3A5F]">
        <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-[#1E3A5F] mb-2">
          <Building2 className="w-4 h-4" /> Evidence-Backed Summary
        </div>
        <p className="text-sm text-slate-800 leading-relaxed">{profile.narrative_summary}</p>
        <div className="mt-3 grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
          <div className="rounded bg-slate-50 p-2.5"><span className="text-slate-500">Enterprise Type</span><div className="font-bold text-slate-900">{profile.enterprise_type}</div></div>
          <div className="rounded bg-slate-50 p-2.5"><span className="text-slate-500">Occupation</span><div className="font-bold text-slate-900">{profile.declared_occupation}</div></div>
          <div className="rounded bg-slate-50 p-2.5"><span className="text-slate-500">Operating Period</span><div className="font-bold text-slate-900">{profile.operating_period}</div></div>
          <div className="rounded bg-slate-50 p-2.5"><span className="text-slate-500">Document Coverage</span><div className="font-bold text-slate-900">{profile.document_coverage.coverage_ratio} months ({profile.document_coverage.total_documents} docs)</div></div>
        </div>
      </div>

      {/* Declared vs Evidence Comparison */}
      <div className="card p-5">
        <h2 className="text-sm font-semibold text-slate-900 mb-3">Declared Activities vs Documentary Evidence</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="py-2 pr-3">Declared Activity</th>
                <th className="py-2 pr-3">Support Status</th>
                <th className="py-2 pr-3">Evidence Count</th>
                <th className="py-2">Supporting Txn IDs</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {profile.activity_comparison.map((a, i) => (
                <tr key={i}>
                  <td className="py-2.5 pr-3 font-medium text-slate-900">{a.activity}</td>
                  <td className="py-2.5 pr-3"><span className={`badge ${statusColorClass(a.support_status)}`}>{a.support_status}</span></td>
                  <td className="py-2.5 pr-3 font-semibold">{a.evidence_count}</td>
                  <td className="py-2.5 flex flex-wrap gap-1">
                    {a.transaction_ids.map((id) => <span key={id} className="font-mono text-[10px] bg-slate-100 rounded px-1.5 py-0.5">{id}</span>)}
                    {a.transaction_ids.length === 0 && <span className="text-xs text-[#8A2C2C]">No documentary evidence</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="card p-5 space-y-2">
          <h2 className="text-sm font-semibold text-slate-900">Major Documented Receipt Sources</h2>
          {profile.major_receipt_sources.map((s) => (
            <div key={s.source} className="flex justify-between text-xs border-b border-slate-100 py-1.5">
              <span className="font-medium text-slate-700">{s.source}</span>
              <span className="font-bold text-[#1E5C3A]">{formatINR(s.total)}</span>
            </div>
          ))}
        </div>
        <div className="card p-5 space-y-2">
          <h2 className="text-sm font-semibold text-slate-900">Recurring / Documented Expenses</h2>
          {profile.recurring_expenses.map((s, i) => (
            <div key={i} className="flex justify-between text-xs border-b border-slate-100 py-1.5 gap-3">
              <span className="text-slate-700 truncate">{s.item}</span>
              <span className="font-bold text-[#8A2C2C] whitespace-nowrap">{formatINR(s.total)}</span>
            </div>
          ))}
        </div>
        <div className="card p-5 space-y-2">
          <h2 className="text-sm font-semibold text-slate-900">Customer / Counterparty References (Observed Only)</h2>
          {profile.customer_references.length === 0 ? <div className="text-xs text-slate-500">No named customer references extracted.</div> : profile.customer_references.map((c, i) => (
            <div key={i} className="flex justify-between text-xs py-1">
              <span>{c.name}</span>
              <span className="font-mono text-slate-500">{c.transaction_id}</span>
            </div>
          ))}
        </div>
        <div className="card p-5 space-y-2">
          <h2 className="text-sm font-semibold text-slate-900">Asset-Related Evidence (One-Time Events)</h2>
          {profile.asset_evidence.length === 0 ? <div className="text-xs text-slate-500">No asset sales documented.</div> : profile.asset_evidence.map((a) => (
            <div key={a.transaction_id} className="rounded-lg bg-[#FAF6EE] border border-[#E8DAC0] p-2.5 text-xs">
              <div className="flex justify-between font-bold text-[#5E4111]"><span>{a.transaction_id} ({a.date})</span><span>{formatINR(a.amount)}</span></div>
              <div className="text-[#6E4D16] mt-0.5">{a.description}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Confirmation Modal */}
      {confirmOpen && (
        <div className="fixed inset-0 z-50 bg-[#F1F3F6]/50 flex items-center justify-center p-4">
          <div className="card max-w-md w-full p-6 space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Officer Confirmation — {selectedBorrowerId}</h3>
            <p className="text-xs text-slate-600">
              Confirming finalises the evidence-review profile only. It does <strong>not</strong> constitute a loan approval, rejection, credit score, or repayment capacity decision.
            </p>
            <div>
              <label className="label">Confirming Officer Name</label>
              <input className="input" value={officerName} onChange={(e) => setOfficerName(e.target.value)} />
            </div>
            <div>
              <label className="label">Remarks</label>
              <textarea className="input h-20" value={remarks} onChange={(e) => setRemarks(e.target.value)} />
            </div>
            <label className="flex items-start gap-2 text-xs text-slate-700 cursor-pointer">
              <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} className="mt-0.5" />
              <span>I acknowledge open evidence gaps/uncertainties and confirm I retain full responsibility for any lending decision.</span>
            </label>
            <div className="flex justify-end gap-2">
              <button onClick={() => setConfirmOpen(false)} className="btn-secondary">Cancel</button>
              <button onClick={confirmProfile} disabled={!ack} className="btn-success">Confirm Profile</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
