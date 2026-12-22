import React, { useEffect, useState } from "react";
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend,
  PieChart, Pie, Cell, LineChart, Line,
} from "recharts";
import { CheckCircle2, AlertTriangle } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { CashflowResponse } from "../types/domain";
import { categoryChartColor, formatINR, shortCategory } from "../utils/format";

export const CashFlowPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, toast } = useApp();
  const [cf, setCf] = useState<CashflowResponse | null>(null);
  const [selectedMonth, setSelectedMonth] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.getCashflow(selectedBorrowerId).then((res) => {
      setCf(res);
      setSelectedMonth(null);
    }).catch((e) => toast(e.message, "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, refreshKey]);

  if (!cf) return <div className="p-8 text-slate-500">Calculating exact Decimal cash flow…</div>;
  const t = cf.totals;

  const monthlyChart = cf.monthly.map((m) => ({
    month: m.is_missing_month ? `${m.month_key} (MISSING)` : m.month_key,
    rawMonth: m.month_key,
    Business: Number(m.business_revenue),
    "Agri/Dairy": Number(m.agri_livelihood),
    "Non-Business": Number(m.family_own_transfer) + Number(m.subsidy_benefit) + Number(m.loan_advance) + Number(m.asset_sale),
    Unknown: Number(m.unknown_amount),
    Outflow: Number(m.expense_total),
    Net: Number(m.net_observed_movement),
  }));

  const catPie = cf.category_breakdown
    .filter((c) => Number(c.amount) > 0)
    .map((c) => ({ name: shortCategory(c.category), value: Number(c.amount), raw: c.category, ids: c.transaction_ids }));

  const activeMonthRow = selectedMonth ? cf.monthly.find((m) => m.month_key === selectedMonth) : null;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">Cash Flow Reconstruction</h1>
          <p className="text-sm text-slate-500">
            Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Exact Python Decimal engine · Coverage: <strong>{cf.coverage_ratio}</strong> months
          </p>
        </div>
        <div className={`badge px-3 py-1.5 text-xs ${cf.reconciliation.status === "EXACT" ? "bg-[#EBF4EE] text-[#1E5C3A]" : "bg-[#F5E4E4] text-[#7A2626]"}`}>
          <CheckCircle2 className="w-3.5 h-3.5" /> Reconciliation: {cf.reconciliation.status}
        </div>
      </div>

      {/* Warning banner if missing months */}
      {cf.missing_months.length > 0 && (
        <div className="rounded-xl border border-[#DECBA6] bg-[#FAF6EE] p-3.5 text-xs text-[#5E4111] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-[#7A5518] shrink-0" />
          <span>
            <strong>Missing months detected (never filled with estimates):</strong> {cf.missing_months.join(", ")}
          </span>
        </div>
      )}

      {/* Summary KPI Cards separating buckets strictly */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="card p-4">
          <div className="text-[11px] font-medium text-slate-500">Total Observed Inflow</div>
          <div className="text-xl font-bold text-slate-900 mt-1">{formatINR(t.total_inflow)}</div>
          <div className="text-[10px] text-slate-500 mt-0.5">{t.excluded_dup_count} confirmed dup(s) excluded</div>
        </div>
        <div className="card p-4">
          <div className="text-[11px] font-medium text-slate-500">Business / Livelihood Inflow</div>
          <div className="text-xl font-bold text-[#1E5C3A] mt-1">{formatINR(t.operating_and_livelihood_inflow)}</div>
          <div className="text-[10px] text-slate-500 mt-0.5">Biz: {formatINR(t.business_revenue)} · Agri/Dairy: {formatINR(t.agri_livelihood)}</div>
        </div>
        <div className="card p-4">
          <div className="text-[11px] font-medium text-slate-500">Non-Business Inflows (Separate)</div>
          <div className="text-xl font-bold text-[#475569] mt-1">{formatINR(t.non_business_inflows)}</div>
          <div className="text-[10px] text-slate-500 mt-0.5">Transfers / Subsidy / Loans / Assets</div>
        </div>
        <div className="card p-4">
          <div className="text-[11px] font-medium text-slate-500">UNKNOWN (Isolated)</div>
          <div className="text-xl font-bold text-slate-700 mt-1">{formatINR(t.unknown_amount)}</div>
          <div className="text-[10px] text-[#7A5518] mt-0.5">Not counted as verified income</div>
        </div>
      </div>

      {/* Detailed Category Buckets */}
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-2.5">
        {[
          ["Business Rev", t.business_revenue, "text-[#1E3A5F]"],
          ["Agri/Dairy", t.agri_livelihood, "text-[#1E5C3A]"],
          ["Family/Own", t.family_own_transfer, "text-[#475569]"],
          ["Subsidy", t.subsidy_benefit, "text-[#475569]"],
          ["Loan/Advance", t.loan_advance, "text-[#334155]"],
          ["Asset Sale", t.asset_sale, "text-[#7A5518]"],
          ["Expenses", t.expense_total, "text-[#8A2C2C]"],
          ["Net Observed*", t.net_observed_movement, "text-slate-900"],
        ].map(([lbl, val, cls]) => (
          <div key={String(lbl)} className="rounded-lg border border-slate-200 bg-white p-2.5">
            <div className="text-[10px] uppercase font-semibold text-slate-500">{lbl}</div>
            <div className={`text-sm font-bold mt-0.5 ${cls}`}>{formatINR(String(val))}</div>
          </div>
        ))}
      </div>
      <div className="text-[11px] text-slate-500 italic">*{cf.reconciliation.disclaimer}</div>

      {/* Charts */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <div className="card p-5 xl:col-span-2">
          <h2 className="text-sm font-semibold text-slate-900 mb-2">Monthly Category Breakdown (Click bar to view contributing txn IDs)</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={monthlyChart}
                onClick={(state) => {
                  const rm = state?.activePayload?.[0]?.payload?.rawMonth;
                  if (rm) setSelectedMonth(rm);
                }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(val: number) => formatINR(val)} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="Business" stackId="a" fill="#1E3A5F" />
                <Bar dataKey="Agri/Dairy" stackId="a" fill="#4B6B7A" />
                <Bar dataKey="Non-Business" stackId="a" fill="#8A99A8" />
                <Bar dataKey="Unknown" stackId="a" fill="#C1C7CE" />
                <Bar dataKey="Outflow" fill="#8E4B4B" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-2">8-Category Share</h2>
          <div className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={catPie} dataKey="value" nameKey="name" innerRadius={48} outerRadius={82}>
                  {catPie.map((e) => <Cell key={e.raw} fill={categoryChartColor(e.raw)} />)}
                </Pie>
                <Tooltip formatter={(v: number) => formatINR(v)} />
                <Legend wrapperStyle={{ fontSize: 10 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Calculation Trail Drawer when month clicked */}
      {activeMonthRow && (
        <div className="card p-4 border-[#D3DCE8] bg-[#F4F6F9] text-xs space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-bold text-[#1E3A5F]">Calculation Trail — {activeMonthRow.month_key}</span>
            <button onClick={() => setSelectedMonth(null)} className="text-[#1E3A5F] hover:underline">Close</button>
          </div>
          <div>Inflow: <strong>{formatINR(activeMonthRow.total_inflow)}</strong> · Outflow: <strong>{formatINR(activeMonthRow.total_outflow)}</strong> · Net Observed: <strong>{formatINR(activeMonthRow.net_observed_movement)}</strong></div>
          <div className="flex flex-wrap gap-1.5">
            {activeMonthRow.contributing_txn_ids.map((tid) => (
              <span key={tid} className="font-mono bg-white border border-[#D3DCE8] rounded px-2 py-0.5">{tid}</span>
            ))}
          </div>
        </div>
      )}

      {/* Trend Line */}
      <div className="card p-5">
        <h2 className="text-sm font-semibold text-slate-900 mb-2">Monthly Net Observed Movement Trend (No Projections / No Filled Gaps)</h2>
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={monthlyChart}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="month" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v: number) => formatINR(v)} />
              <Line type="monotone" dataKey="Net" stroke="#1E3A5F" strokeWidth={2} dot={{ r: 4 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
};
