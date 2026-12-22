import React, { useEffect, useState } from "react";
import { AlertTriangle, CalendarRange } from "lucide-react";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from "recharts";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { SeasonalPattern } from "../types/domain";
import { formatINR } from "../utils/format";

export const SeasonalityPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, toast } = useApp();
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.getSeasonality(selectedBorrowerId).then(setData).catch((e) => toast(e.message, "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, refreshKey]);

  if (!data) return <div className="p-8 text-slate-500">Loading seasonality intelligence…</div>;

  const series = (data.monthly_series || []).map((m: any) => ({
    month: m.is_missing_month ? `${m.month_key}*` : m.month_key,
    "Agri & Dairy": Number(m.agri_livelihood),
    "Business Rev": Number(m.business_revenue),
    "Asset Sale (One-off)": Number(m.asset_sale),
    "Transfers/Subsidy/Loan": Number(m.family_own_transfer) + Number(m.subsidy_benefit) + Number(m.loan_advance),
  }));

  const labelStyle = (lbl: string) => {
    if (lbl === "OBSERVED_RECURRING_PATTERN") return "bg-[#EBF4EE] text-[#1E5C3A]";
    if (lbl === "POSSIBLE_SEASONAL_PATTERN") return "bg-[#E6ECF3] text-[#1E3A5F]";
    if (lbl === "EXCEPTIONAL_ONE_TIME_RECEIPT") return "bg-[#F5EEDC] text-[#6E4D16]";
    return "bg-slate-200 text-slate-700";
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-[#1B2430]">Seasonality & Livelihood Intelligence</h1>
        <p className="text-sm text-slate-500">
          Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Peak-season spikes are never annualised as guaranteed income.
        </p>
      </div>

      <div className="rounded-xl border border-[#DECBA6] bg-[#FAF6EE] p-3.5 text-xs text-[#5E4111] flex items-start gap-2">
        <AlertTriangle className="w-4 h-4 text-[#7A5518] shrink-0 mt-0.5" />
        <div>
          <strong>Anti-Annualisation Safeguard:</strong> {data.note}
          {data.missing_months?.length > 0 && (
            <div className="mt-1">Missing months (left empty, never estimated): <strong>{data.missing_months.join(", ")}</strong></div>
          )}
        </div>
      </div>

      <div className="card p-5">
        <h2 className="text-sm font-semibold text-slate-900 mb-3 flex items-center gap-2">
          <CalendarRange className="w-4 h-4 text-[#1E3A5F]" /> Monthly Recurring vs Seasonal vs One-Time Receipts
        </h2>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={series}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v: number) => formatINR(v)} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="Agri & Dairy" fill="#4B6B7A" />
              <Bar dataKey="Business Rev" fill="#1E3A5F" />
              <Bar dataKey="Asset Sale (One-off)" fill="#9A7B4F" />
              <Bar dataKey="Transfers/Subsidy/Loan" fill="#8A99A8" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {(data.patterns || []).map((p: SeasonalPattern, idx: number) => (
          <div key={`${p.title}-${idx}`} className="card p-5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className={`badge ${labelStyle(p.pattern_label)}`}>{p.pattern_label}</span>
              <span className="text-sm font-bold text-slate-900">{formatINR(p.total_amount)}</span>
            </div>
            <h3 className="text-base font-bold text-slate-900">{p.title}</h3>
            <p className="text-xs text-slate-700">{p.description}</p>
            <div className="text-xs text-slate-600"><strong>Months observed:</strong> {p.months.join(", ") || "Unspecified"}</div>
            <div className="text-[11px] text-[#6E4D16] bg-[#FAF6EE] border border-[#E8DAC0] rounded p-2">
              {p.caveat}
            </div>
            <div className="flex flex-wrap gap-1">
              {p.transaction_ids.map((id) => (
                <span key={id} className="font-mono text-[10px] bg-slate-100 rounded px-1.5 py-0.5 text-slate-700">{id}</span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
