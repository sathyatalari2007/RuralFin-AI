import React, { useEffect, useState } from "react";
import { Archive, FolderOpen, Plus, Search } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { Borrower } from "../types/domain";
import { statusColorClass } from "../utils/format";

export const BorrowersPage: React.FC = () => {
  const { setActivePage, setSelectedBorrowerId, selectedBorrowerId, triggerRefresh, refreshKey, toast } = useApp();
  const [list, setList] = useState<Borrower[]>([]);
  const [search, setSearch] = useState("");
  const [activityFilter, setActivityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [showArchived, setShowArchived] = useState(false);

  const load = () => {
    api.listBorrowers({
      search: search || undefined,
      activity_type: activityFilter || undefined,
      status: statusFilter || undefined,
      include_archived: showArchived,
    }).then(setList).catch((e) => toast(e.message, "error"));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search, activityFilter, statusFilter, showArchived, refreshKey]);

  const activities = Array.from(new Set(list.map((b) => b.activity_type))).sort();

  const toggleArchive = async (b: Borrower) => {
    try {
      await api.updateBorrower(b.borrower_id, { is_archived: b.is_archived ? 0 : 1 });
      toast(`${b.borrower_id} ${b.is_archived ? "restored" : "archived"}.`, "info");
      triggerRefresh();
      load();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">Borrower Selection Portal</h1>
          <p className="text-sm text-slate-500">Strict borrower-level isolation — transactions and analyses never mix across cases.</p>
        </div>
        <button onClick={() => setActivePage("register")} className="btn-primary">
          <Plus className="w-4 h-4" /> Register New Fictional Borrower
        </button>
      </div>

      {/* Filters */}
      <div className="card p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
          <input
            className="input pl-10"
            placeholder="Search by Borrower ID, name, or village…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select className="input w-48" value={activityFilter} onChange={(e) => setActivityFilter(e.target.value)}>
          <option value="">All Activity Types</option>
          {activities.map((a) => <option key={a} value={a}>{a}</option>)}
        </select>
        <select className="input w-48" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All Case Statuses</option>
          <option value="NEW">NEW</option>
          <option value="PROCESSING">PROCESSING</option>
          <option value="REVIEW_REQUIRED">REVIEW_REQUIRED</option>
          <option value="CONFIRMED">CONFIRMED</option>
        </select>
        <label className="flex items-center gap-2 text-xs text-slate-600 cursor-pointer">
          <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} />
          Show Archived
        </label>
      </div>

      {/* Borrower Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {list.map((b) => {
          const isSelected = b.borrower_id === selectedBorrowerId;
          return (
            <div
              key={b.borrower_id}
              className={`card p-5 flex flex-col justify-between transition ${isSelected ? "ring-2 ring-[#1E3A5F]/40 border-[#B6C5D8]" : "hover:border-slate-300"}`}
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-[#1E3A5F] bg-[#EEF2F7] px-2 py-0.5 rounded">{b.borrower_id}</span>
                      {b.borrower_id === "BR-001" && (
                        <span className="badge bg-[#EEF2F7] text-[#334155]">DEMO TWIST CASE</span>
                      )}
                    </div>
                    <h3 className="text-lg font-bold text-slate-900 mt-1.5">{b.name}</h3>
                    <p className="text-xs text-slate-500">{b.occupation} · {b.activity_type}</p>
                  </div>
                  <span className={`badge ${statusColorClass(b.case_status)}`}>{b.case_status}</span>
                </div>

                <div className="mt-4 grid grid-cols-2 gap-2 text-xs">
                  <div className="rounded-lg bg-slate-50 p-2">
                    <div className="text-slate-500">Documents</div>
                    <div className="text-sm font-bold text-slate-900">{b.document_count ?? 0}</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 p-2">
                    <div className="text-slate-500">Transactions</div>
                    <div className="text-sm font-bold text-slate-900">{b.transaction_count ?? 0}</div>
                  </div>
                  <div className="rounded-lg bg-[#FAF6EE] p-2">
                    <div className="text-[#7A5518]">Open Gaps</div>
                    <div className="text-sm font-bold text-[#5E4111]">{b.missing_evidence_count ?? 0}</div>
                  </div>
                  <div className="rounded-lg bg-[#FAF6EE] p-2">
                    <div className="text-[#7A5518]">Dup Reviews</div>
                    <div className="text-sm font-bold text-[#634412]">{b.duplicate_review_count ?? 0}</div>
                  </div>
                </div>

                <div className="mt-3 text-xs text-slate-500 space-y-0.5">
                  <div><span className="font-medium text-slate-700">Period:</span> {b.record_period_start || "—"} to {b.record_period_end || "—"}</div>
                  <div><span className="font-medium text-slate-700">Masked ID:</span> {b.contact_identifier} · {b.district}</div>
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between gap-2">
                <button
                  onClick={() => {
                    setSelectedBorrowerId(b.borrower_id);
                    setActivePage("profile");
                    toast(`Opened case workspace for ${b.borrower_id} — ${b.name}`, "success");
                  }}
                  className="btn-primary flex-1"
                >
                  <FolderOpen className="w-3.5 h-3.5" /> Open Case
                </button>
                <button
                  onClick={() => toggleArchive(b)}
                  title={b.is_archived ? "Restore" : "Archive fictional case"}
                  className="btn-secondary px-2.5"
                >
                  <Archive className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
