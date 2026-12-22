import React, { useEffect, useState } from "react";
import { FileDown, FileSpreadsheet, FileText, Download } from "lucide-react";
import { api, authDownloadUrl } from "../api/client";
import { useApp } from "../context/AppContext";
import { formatINR } from "../utils/format";

export const ReportsPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, toast } = useApp();
  const [reports, setReports] = useState<any[]>([]);
  const [generating, setGenerating] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.listReports(selectedBorrowerId).then(setReports).catch(() => {});
  }, [selectedBorrowerId, refreshKey]);

  const gen = async (fmt: "pdf" | "xlsx" | "csv") => {
    setGenerating(fmt);
    try {
      const res = await api.generateReport(selectedBorrowerId, fmt);
      toast(`Generated ${fmt.toUpperCase()} report: ${res.file_name}`, "success");
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setGenerating(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-[#1B2430]">Financial Evidence Reports</h1>
        <p className="text-sm text-slate-500">
          Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Downloadable PDF, Excel, and CSV evidence reports.
        </p>
      </div>

      <div className="card p-4 bg-[#FAF6EE] border-[#E8DAC0] text-xs text-[#5E4111]">
        <strong>Mandatory Report Disclosure:</strong> "This report organises and analyses fictional financial evidence for officer review. It is not a credit assessment or lending recommendation."
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {[
          { fmt: "pdf" as const, title: "PDF Evidence Report", desc: "Full 8-category formatted report with profile, cash-flow, gaps, duplicates, questions & audit refs.", icon: FileText },
          { fmt: "xlsx" as const, title: "Excel Workbook (.xlsx)", desc: "Multi-sheet spreadsheet: Summary, Transactions, Monthly Cashflow, Duplicates, Gaps, Questions & Audit.", icon: FileSpreadsheet },
          { fmt: "csv" as const, title: "Transaction Ledger (.csv)", desc: "UTF-8 CSV export retaining original Telugu/English descriptions and exclusion flags.", icon: FileDown },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <div key={item.fmt} className="card p-5 flex flex-col justify-between gap-4">
              <div>
                <div className="p-2.5 w-fit rounded-lg bg-[#EEF2F7] text-[#1E3A5F] mb-3"><Icon className="w-5 h-5" /></div>
                <h3 className="text-base font-bold text-slate-900">{item.title}</h3>
                <p className="text-xs text-slate-600 mt-1">{item.desc}</p>
              </div>
              <button onClick={() => gen(item.fmt)} disabled={generating === item.fmt} className="btn-primary w-full">
                {generating === item.fmt ? "Generating…" : `Generate ${item.fmt.toUpperCase()}`}
              </button>
            </div>
          );
        })}
      </div>

      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-200 font-semibold text-sm text-slate-900">Generated Reports ({reports.length})</div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-left uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5">Report File</th>
                <th className="px-4 py-2.5">Format</th>
                <th className="px-4 py-2.5">Inflow / Outflow</th>
                <th className="px-4 py-2.5">Reconciled</th>
                <th className="px-4 py-2.5">Generated At</th>
                <th className="px-4 py-2.5">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {reports.map((r) => (
                <tr key={r.report_id}>
                  <td className="px-4 py-2.5 font-mono font-medium text-slate-900">{r.file_name}</td>
                  <td className="px-4 py-2.5 uppercase font-bold text-[#1E3A5F]">{r.format}</td>
                  <td className="px-4 py-2.5">{formatINR(r.summary?.total_inflow)} / {formatINR(r.summary?.total_outflow)}</td>
                  <td className="px-4 py-2.5 font-semibold text-[#1E5C3A]">{r.summary?.reconciliation_status}</td>
                  <td className="px-4 py-2.5 text-slate-500">{r.generated_at}</td>
                  <td className="px-4 py-2.5">
                    <a href={authDownloadUrl(`/api/reports/${r.report_id}/download`)} className="btn-secondary text-xs py-1 px-2.5">
                      <Download className="w-3.5 h-3.5" /> Download
                    </a>
                  </td>
                </tr>
              ))}
              {reports.length === 0 && (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500">No reports generated yet for {selectedBorrowerId}.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
