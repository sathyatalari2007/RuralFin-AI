import React, { useEffect, useState } from "react";
import { SlidersHorizontal, Trash2, AlertTriangle } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { TransactionRecord } from "../types/domain";
import { formatINR, shortCategory } from "../utils/format";

export const ScenariosPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, toast } = useApp();
  const [txns, setTxns] = useState<TransactionRecord[]>([]);
  const [scenarios, setScenarios] = useState<any[]>([]);
  const [name, setName] = useState("");
  const [excludedIds, setExcludedIds] = useState<string[]>([]);
  const [includedIds, setIncludedIds] = useState<string[]>([]);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.listTransactions(selectedBorrowerId).then(setTxns);
    api.listScenarios(selectedBorrowerId).then(setScenarios);
  }, [selectedBorrowerId, refreshKey]);

  const toggleExclude = (id: string) =>
    setExcludedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  const toggleInclude = (id: string) =>
    setIncludedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

  const createScenario = async () => {
    if (!name.trim()) return toast("Enter a scenario label first.", "warning");
    try {
      await api.createScenario(selectedBorrowerId, {
        name,
        excluded_txn_ids: excludedIds,
        included_txn_ids: includedIds,
      });
      toast("UNVERIFIED scenario computed without modifying original records.", "success");
      setName("");
      setExcludedIds([]);
      setIncludedIds([]);
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-[#1B2430]">Scenario Comparison Studio</h1>
        <p className="text-sm text-slate-500">
          Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Explore what-if totals without ever altering observed facts.
        </p>
      </div>

      <div className="rounded-xl border border-[#DECBA6] bg-[#FAF6EE] p-3.5 text-xs font-semibold text-[#5E4111] flex items-center gap-2">
        <AlertTriangle className="w-4 h-4 text-[#7A5518]" />
        UNVERIFIED SCENARIO – NOT A CONFIRMED FINANCIAL FACT
      </div>

      <div className="card p-5 space-y-4">
        <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
          <SlidersHorizontal className="w-4 h-4 text-[#1E3A5F]" /> Build Comparison Scenario
        </h2>
        <div className="flex flex-wrap gap-3">
          <input className="input flex-1 min-w-[240px]" placeholder="Scenario name (e.g. Exclude tractor sale & unknown note)" value={name} onChange={(e) => setName(e.target.value)} />
          <button onClick={createScenario} className="btn-primary">Compute Delta</button>
        </div>

        <div className="max-h-64 overflow-y-auto border border-slate-200 rounded-lg divide-y divide-slate-100">
          {txns.map((t) => (
            <div key={t.transaction_id} className="px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
              <div>
                <span className="font-mono font-semibold text-[#1E3A5F] mr-2">{t.transaction_id}</span>
                <span className="font-medium text-slate-800">{t.original_description}</span>
                <span className="ml-2 text-slate-500">({shortCategory(t.category)} · {formatINR(t.amount_decimal)})</span>
              </div>
              <div className="flex items-center gap-3">
                {t.is_excluded_from_totals ? (
                  <label className="flex items-center gap-1 cursor-pointer text-[#1E5C3A]">
                    <input type="checkbox" checked={includedIds.includes(t.transaction_id)} onChange={() => toggleInclude(t.transaction_id)} />
                    Include Back
                  </label>
                ) : (
                  <label className="flex items-center gap-1 cursor-pointer text-[#8A2C2C]">
                    <input type="checkbox" checked={excludedIds.includes(t.transaction_id)} onChange={() => toggleExclude(t.transaction_id)} />
                    Exclude in Scenario
                  </label>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Saved Scenarios */}
      <div className="space-y-4">
        {scenarios.map((s) => (
          <div key={s.scenario_id} className="card p-5 space-y-3 border-[#E8DAC0]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="badge bg-[#F5EEDC] text-[#5E4111] mb-1">{s.label_banner}</span>
                <h3 className="text-base font-bold text-slate-900">{s.name}</h3>
              </div>
              <button onClick={async () => { await api.deleteScenario(s.scenario_id); triggerRefresh(); }} className="btn-secondary text-xs text-[#8A2C2C] py-1">
                <Trash2 className="w-3.5 h-3.5" /> Delete
              </button>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
              <div className="rounded-lg bg-slate-50 p-3">
                <div className="font-semibold text-slate-500">Baseline Observed Inflow</div>
                <div className="text-lg font-bold text-slate-900">{formatINR(s.baseline_snapshot.total_inflow)}</div>
              </div>
              <div className="rounded-lg bg-[#FAF6EE] p-3">
                <div className="font-semibold text-[#7A5518]">Scenario Inflow (UNVERIFIED)</div>
                <div className="text-lg font-bold text-[#5E4111]">{formatINR(s.scenario_snapshot.total_inflow)}</div>
              </div>
              <div className="rounded-lg bg-[#EEF2F7] p-3">
                <div className="font-semibold text-[#1E3A5F]">Exact Delta</div>
                <div className="text-lg font-bold text-[#1E3A5F]">{formatINR(s.delta_snapshot.total_inflow)}</div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
