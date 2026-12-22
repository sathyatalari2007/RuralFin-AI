import React, { useEffect, useState } from "react";
import { Bot, Play, ArrowRight } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { AgentRun } from "../types/domain";
import { statusColorClass } from "../utils/format";

export const AgentsPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, toast } = useApp();
  const [data, setData] = useState<any>(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.getAgents(selectedBorrowerId).then(setData).catch((e) => toast(e.message, "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, refreshKey]);

  const rerun = async () => {
    setRunning(true);
    try {
      await api.runPipeline(selectedBorrowerId, true);
      toast(`Coordinator executed all 4 agents for ${selectedBorrowerId}.`, "success");
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setRunning(false);
    }
  };

  const runs: AgentRun[] = data?.runs || [];
  const latestByAgent = new Map<string, AgentRun>();
  for (const r of runs) {
    if (!latestByAgent.has(r.agent_name)) latestByAgent.set(r.agent_name, r);
  }
  const order = ["AGENT_A_EXTRACTION", "AGENT_B_CLASSIFICATION", "AGENT_C_CASHFLOW", "AGENT_D_STORY_QUERY", "COORDINATOR"];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">AI Agent Workflow & Coordinator</h1>
          <p className="text-sm text-slate-500">
            Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · LLM Mode: <strong>{data?.llm?.mode_label || "Loading…"}</strong>
          </p>
        </div>
        <button onClick={rerun} disabled={running} className="btn-primary">
          <Play className="w-4 h-4" /> {running ? "Executing Pipeline…" : "Re-run Full Pipeline"}
        </button>
      </div>

      {/* Pipeline Visual */}
      <div className="flex flex-wrap items-center gap-3">
        {order.map((name, idx) => {
          const r = latestByAgent.get(name);
          return (
            <React.Fragment key={name}>
              <div className="card p-4 min-w-[210px] flex-1 space-y-2">
                <div className="flex items-center justify-between">
                  <Bot className="w-4 h-4 text-[#1E3A5F]" />
                  <span className={`badge ${statusColorClass(r?.status || "PENDING")}`}>{r?.status || "PENDING"}</span>
                </div>
                <div className="text-xs font-bold text-slate-900">{name}</div>
                <div className="text-[11px] text-slate-600 leading-snug">{r?.summary_message || "Not executed yet."}</div>
                {r && (
                  <div className="text-[10px] text-slate-400 font-mono">
                    in:{r.input_count} → out:{r.output_count} · {r.execution_ms}ms
                  </div>
                )}
              </div>
              {idx < order.length - 1 && <ArrowRight className="w-4 h-4 text-slate-400 hidden xl:block shrink-0" />}
            </React.Fragment>
          );
        })}
      </div>

      {/* Execution History Log */}
      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-200 font-semibold text-sm text-slate-900">
          Detailed Agent Execution Log (Zero Private Chain-of-Thought Stored)
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-left uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2">Timestamp</th>
                <th className="px-4 py-2">Agent</th>
                <th className="px-4 py-2">Status</th>
                <th className="px-4 py-2">In / Out</th>
                <th className="px-4 py-2">Time</th>
                <th className="px-4 py-2">Summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {runs.map((r) => (
                <tr key={r.run_id}>
                  <td className="px-4 py-2 font-mono text-slate-500 whitespace-nowrap">{r.started_at}</td>
                  <td className="px-4 py-2 font-semibold text-[#1E3A5F]">{r.agent_name}</td>
                  <td className="px-4 py-2"><span className={`badge ${statusColorClass(r.status)}`}>{r.status}</span></td>
                  <td className="px-4 py-2 font-mono">{r.input_count} / {r.output_count}</td>
                  <td className="px-4 py-2 font-mono">{r.execution_ms} ms</td>
                  <td className="px-4 py-2 text-slate-700">{r.summary_message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
