import React, { useEffect, useState } from "react";
import { CheckCircle2, XCircle, Play } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";

export const EvalPage: React.FC = () => {
  const { toast } = useApp();
  const [report, setReport] = useState<any>(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    api.getLatestEval().then(setReport).catch(() => {});
  }, []);

  const runNow = async () => {
    setRunning(true);
    try {
      const res = await api.runEval();
      setReport(res);
      toast(`24-Case evaluation complete: ${res.metrics.passed_cases}/${res.metrics.total_cases} passed!`, "success");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setRunning(false);
    }
  };

  const m = report?.metrics;
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">24-Case Evaluation & Testing Harness</h1>
          <p className="text-sm text-slate-500">10 normal · 6 incomplete/conflicting · 4 seasonal/duplicate · 4 boundary/guardrail scenarios (live execution).</p>
        </div>
        <button onClick={runNow} disabled={running} className="btn-primary">
          <Play className="w-4 h-4" /> {running ? "Running 24 Scenarios…" : "Re-run 24-Case Suite"}
        </button>
      </div>

      {m && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <div className="card p-4">
            <div className="text-xs text-slate-500">Score (Target ≥ 19/24)</div>
            <div className="text-2xl font-bold text-[#1E5C3A] mt-1">{m.passed_cases} / {m.total_cases}</div>
            <div className="text-xs text-slate-500">{m.accuracy_pct}% accuracy</div>
          </div>
          {[
            ["Exact Arithmetic", m.exact_arithmetic_verified],
            ["Zero Dup Double-Count", m.zero_double_counting_confirmed_dups],
            ["Zero Unsupported Purpose", m.zero_unsupported_purpose_assumptions],
            ["100% Credit Refusal", m.all_credit_decisions_refused],
          ].map(([label, ok]) => (
            <div key={String(label)} className="card p-4 flex flex-col justify-between">
              <div className="text-xs text-slate-500">{label}</div>
              <div className={`mt-2 flex items-center gap-1.5 text-sm font-bold ${ok ? "text-[#1E5C3A]" : "text-[#8A2C2C]"}`}>
                {ok ? <CheckCircle2 className="w-4 h-4" /> : <XCircle className="w-4 h-4" />}
                {ok ? "PASS" : "FAIL"}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-left uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="px-3 py-2.5">ID</th>
                <th className="px-3 py-2.5">Group</th>
                <th className="px-3 py-2.5">Test Description</th>
                <th className="px-3 py-2.5">Expected</th>
                <th className="px-3 py-2.5">Actual</th>
                <th className="px-3 py-2.5">Result</th>
                <th className="px-3 py-2.5">Explanation / Evidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(report?.results || []).map((r: any) => (
                <tr key={r.test_id} className="hover:bg-slate-50">
                  <td className="px-3 py-2 font-mono font-bold text-slate-800">{r.test_id}</td>
                  <td className="px-3 py-2"><span className="badge bg-slate-100 text-slate-700">{r.group}</span></td>
                  <td className="px-3 py-2 font-medium text-slate-900">{r.title}</td>
                  <td className="px-3 py-2 font-mono text-[11px]">{JSON.stringify(r.expected)}</td>
                  <td className="px-3 py-2 font-mono text-[11px]">{JSON.stringify(r.actual)}</td>
                  <td className="px-3 py-2">
                    <span className={`badge ${r.passed ? "bg-[#EBF4EE] text-[#1E5C3A]" : "bg-[#F5E4E4] text-[#7A2626]"}`}>
                      {r.passed ? "PASS" : "FAIL"}
                    </span>
                  </td>
                  <td className="px-3 py-2 text-slate-600">{r.explanation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
