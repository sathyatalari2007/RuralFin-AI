import React, { useEffect, useState } from "react";
import {
  Users, FileText, ListOrdered, Clock, CopyCheck, Copy, AlertTriangle, CheckCircle2, ArrowRight,
} from "lucide-react";
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid,
  PieChart, Pie, Cell, Legend,
} from "recharts";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { categoryChartColor, formatINR, shortCategory, statusColorClass } from "../utils/format";

export const OverviewPage: React.FC = () => {
  const { refreshKey, setActivePage, setSelectedBorrowerId } = useApp();
  const [data, setData] = useState<any>(null);
  const [filterBorrower, setFilterBorrower] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api.overview(filterBorrower || undefined)
      .then(setData)
      .finally(() => setLoading(false));
  }, [refreshKey, filterBorrower]);

  if (loading && !data) return <div className="p-8 text-slate-500">Loading dashboard metrics from database…</div>;
  if (!data) return <div className="p-8 text-[#8A2C2C]">Unable to load overview metrics.</div>;

  const k = data.kpis;
  const kpiCards = [
    { label: "Total Borrower Profiles", value: k.total_borrowers, icon: Users, color: "text-[#1E3A5F] bg-[#EEF2F7]" },
    { label: "Uploaded Documents", value: k.total_documents, icon: FileText, color: "text-[#475569] bg-[#F1F3F6]" },
    { label: "Extracted Transactions", value: k.total_transactions, icon: ListOrdered, color: "text-slate-700 bg-slate-100" },
    { label: "Awaiting Classification", value: k.awaiting_classification, icon: Clock, color: "text-[#7A5518] bg-[#FAF6EE]" },
    { label: "Confirmed Duplicates", value: k.confirmed_duplicates, icon: CopyCheck, color: "text-[#1E5C3A] bg-[#F2F7F4]" },
    { label: "Probable Dup Candidates", value: k.probable_duplicate_candidates, icon: Copy, color: "text-[#7A5518] bg-[#FAF6EE]" },
    { label: "Unresolved Evidence Gaps", value: k.unresolved_evidence_gaps, icon: AlertTriangle, color: "text-[#8A2C2C] bg-[#FAF2F2]" },
    { label: "Confirmed Profiles", value: k.completed_profiles, icon: CheckCircle2, color: "text-[#1E5C3A] bg-[#F2F7F4]" },
  ];

  const catPie = (data.category_distribution || [])
    .filter((c: any) => Number(c.amount) > 0)
    .map((c: any) => ({ name: shortCategory(c.category), value: Number(c.amount), raw: c.category }));

  const monthlyData = (data.monthly_movement || []).map((m: any) => ({
    month: m.month_key,
    Inflow: Number(m.total_inflow),
    Outflow: Number(m.total_outflow),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">Overview Dashboard</h1>
          <p className="text-sm text-slate-500">Live evidence metrics calculated deterministically from the SQLite database.</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            className="input w-56"
            value={filterBorrower}
            onChange={(e) => setFilterBorrower(e.target.value)}
          >
            <option value="">All Borrowers (Portfolio)</option>
            {(data.recent_borrowers || []).map((b: any) => (
              <option key={b.borrower_id} value={b.borrower_id}>
                {b.borrower_id} — {b.name}
              </option>
            ))}
          </select>
          <button onClick={() => setActivePage("borrowers")} className="btn-secondary">
            Open Borrower Portal <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        {kpiCards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="card p-4 flex items-center justify-between">
              <div>
                <div className="text-xs font-medium text-slate-500">{c.label}</div>
                <div className="text-xl font-semibold text-[#1B2430] mt-1">{c.value}</div>
              </div>
              <div className={`p-2.5 rounded-lg ${c.color}`}>
                <Icon className="w-5 h-5" />
              </div>
            </div>
          );
        })}
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="card p-5 xl:col-span-2">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Monthly Observed Inflow vs Outflow</h2>
              <p className="text-xs text-slate-500">Total inflow: {formatINR(data.cashflow_totals.total_inflow)} · Total outflow: {formatINR(data.cashflow_totals.total_outflow)}</p>
            </div>
          </div>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={monthlyData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Legend />
                <Bar dataKey="Inflow" fill="#1E3A5F" radius={[4, 4, 0, 0]} />
                <Bar dataKey="Outflow" fill="#8E4B4B" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">Category Distribution (INR)</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={catPie} dataKey="value" nameKey="name" innerRadius={50} outerRadius={85} paddingAngle={2}>
                  {catPie.map((entry: any) => (
                    <Cell key={entry.raw} fill={categoryChartColor(entry.raw)} />
                  ))}
                </Pie>
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Lower Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">Borrower Activity Distribution</h2>
          <div className="space-y-2">
            {(data.activity_distribution || []).map((a: any) => (
              <div key={a.name} className="flex items-center justify-between text-sm">
                <span className="text-slate-700">{a.name}</span>
                <span className="badge bg-[#EEF2F7] text-[#1E3A5F]">{a.value}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">Document Processing Status</h2>
          <div className="space-y-2">
            {(data.document_status_distribution || []).map((d: any) => (
              <div key={d.name} className="flex items-center justify-between text-sm">
                <span className={`badge ${statusColorClass(d.name)}`}>{d.name}</span>
                <span className="font-semibold text-slate-800">{d.value}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">Open Evidence Exception Trends</h2>
          <div className="space-y-2">
            {(data.evidence_gap_trends || []).map((g: any) => (
              <div key={g.name} className="flex items-center justify-between text-xs">
                <span className="text-slate-700 font-medium">{g.name}</span>
                <span className="badge bg-[#F5EEDC] text-[#6E4D16]">{g.value}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Recent Cases + Critical Alerts + Agent Status */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <div className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-900">Recent Borrower Cases</h2>
            <button onClick={() => setActivePage("borrowers")} className="text-xs font-semibold text-[#1E3A5F] hover:underline">View all</button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="py-2 pr-3">ID</th>
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Occupation</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(data.recent_borrowers || []).map((b: any) => (
                  <tr
                    key={b.borrower_id}
                    onClick={() => { setSelectedBorrowerId(b.borrower_id); setActivePage("cashflow"); }}
                    className="cursor-pointer hover:bg-slate-50"
                  >
                    <td className="py-2 pr-3 font-mono text-xs font-semibold text-[#1E3A5F]">{b.borrower_id}</td>
                    <td className="py-2 pr-3 font-medium text-slate-900">{b.name}</td>
                    <td className="py-2 pr-3 text-slate-600">{b.occupation}</td>
                    <td className="py-2"><span className={`badge ${statusColorClass(b.case_status)}`}>{b.case_status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold text-slate-900">Critical Evidence Alerts</h2>
            <button onClick={() => setActivePage("gaps")} className="text-xs font-semibold text-[#1E3A5F] hover:underline">Open Queue</button>
          </div>
          <div className="space-y-2.5 max-h-64 overflow-y-auto">
            {(data.critical_alerts || []).map((a: any) => (
              <div key={a.gap_id} className="rounded-lg border border-[#E5C9C9] bg-[#FAF2F2] p-3 text-xs">
                <div className="flex items-center justify-between mb-1">
                  <span className="font-semibold text-[#6B2121]">{a.gap_type}</span>
                  <span className="font-mono text-[#8A2C2C]">{a.borrower_id}</span>
                </div>
                <div className="text-[#7A2626]">{a.description}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card p-5">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-semibold text-slate-900">Recent AI Agent Executions</h2>
          <button onClick={() => setActivePage("agents")} className="text-xs font-semibold text-[#1E3A5F] hover:underline">Inspect Workflow</button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="text-left text-slate-500 border-b border-slate-200">
              <tr>
                <th className="py-2 pr-3">Borrower</th>
                <th className="py-2 pr-3">Agent</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Duration</th>
                <th className="py-2">Summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data.recent_agent_runs || []).map((r: any) => (
                <tr key={r.run_id}>
                  <td className="py-2 pr-3 font-mono font-semibold text-slate-800">{r.borrower_id}</td>
                  <td className="py-2 pr-3 font-medium text-[#1E3A5F]">{r.agent_name}</td>
                  <td className="py-2 pr-3"><span className={`badge ${statusColorClass(r.status)}`}>{r.status}</span></td>
                  <td className="py-2 pr-3 text-slate-500">{r.execution_ms} ms</td>
                  <td className="py-2 text-slate-600">{r.summary_message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
