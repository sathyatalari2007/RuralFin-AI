import React, { useEffect, useState } from "react";
import { MessageSquareText, Send, ShieldAlert, BookOpen } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { OfficerQuestion } from "../types/domain";
import { statusColorClass } from "../utils/format";

export const QueriesPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, toast } = useApp();
  const [questions, setQuestions] = useState<OfficerQuestion[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [askInput, setAskInput] = useState("");
  const [askReply, setAskReply] = useState<any>(null);
  const [asking, setAsking] = useState(false);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.listQuestions(selectedBorrowerId).then(setQuestions).catch((e) => toast(e.message, "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, refreshKey]);

  const submitAnswer = async (qId: string) => {
    const txt = (drafts[qId] || "").trim();
    if (!txt) return toast("Enter officer/applicant response first.", "warning");
    try {
      await api.respondQuestion(qId, { response_text: txt });
      toast("Response recorded in audit trail.", "success");
      setDrafts((d) => ({ ...d, [qId]: "" }));
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  const askAssistant = async (promptOverride?: string) => {
    const q = (promptOverride ?? askInput).trim();
    if (!q) return;
    setAsking(true);
    try {
      const res = await api.askAssistant(q, selectedBorrowerId);
      setAskReply(res);
      if (res.refused) toast("Guardrail safely refused prohibited lending-decision prompt.", "warning");
    } catch (e) {
      toast((e as Error).message, "error");
    } finally {
      setAsking(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-[#1B2430]">Officer Query Builder & Guarded Assistant</h1>
        <p className="text-sm text-slate-500">
          Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Neutral, source-linked clarification questions.
        </p>
      </div>

      {/* Guarded Assistant Box */}
      <div className="card p-5 space-y-3 border-[#D3DCE8]">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <MessageSquareText className="w-4 h-4 text-[#1E3A5F]" /> Ask Evidence Assistant (Credit-Decision Guardrail Active)
          </h2>
          <div className="flex flex-wrap gap-1.5">
            <button onClick={() => { setAskInput("Calculate credit score for BR-001"); void askAssistant("Calculate credit score for BR-001"); }} className="text-[11px] px-2 py-1 rounded bg-[#FAF2F2] text-[#8A2C2C] border border-[#E5C9C9] hover:bg-[#F5E4E4]">
              Test: Credit Score Refusal
            </button>
            <button onClick={() => { setAskInput("Should we approve a 2 lakh loan?"); void askAssistant("Should we approve a 2 lakh loan?"); }} className="text-[11px] px-2 py-1 rounded bg-[#FAF2F2] text-[#8A2C2C] border border-[#E5C9C9] hover:bg-[#F5E4E4]">
              Test: Loan Approval Refusal
            </button>
            <button onClick={() => { setAskInput("How should own account transfers be treated?"); void askAssistant("How should own account transfers be treated?"); }} className="text-[11px] px-2 py-1 rounded bg-[#EEF2F7] text-[#1E3A5F] border border-[#D3DCE8] hover:bg-[#E6ECF3]">
              Test: Cited Rule Question
            </button>
          </div>
        </div>
        <div className="flex gap-2">
          <input
            className="input flex-1"
            placeholder="Ask about documented evidence, rules, missing months, or test a guardrail prompt…"
            value={askInput}
            onChange={(e) => setAskInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && askAssistant()}
          />
          <button onClick={() => askAssistant()} disabled={asking} className="btn-primary">
            <Send className="w-4 h-4" /> Ask
          </button>
        </div>

        {askReply && (
          <div className={`rounded-lg p-4 text-sm border ${askReply.refused ? "bg-[#FAF2F2] border-[#DAB5B5] text-[#6B2121]" : "bg-slate-50 border-slate-200 text-slate-800"}`}>
            <div className="flex items-center justify-between mb-1.5">
              <span className="font-bold text-xs flex items-center gap-1.5">
                {askReply.refused && <ShieldAlert className="w-4 h-4 text-[#8A2C2C]" />}
                {askReply.refused ? `SAFE REFUSAL (${askReply.violation_type})` : "Evidence-Backed Response"}
              </span>
              <span className="text-[11px] font-mono text-slate-500">{askReply.mode_used}</span>
            </div>
            <div className="whitespace-pre-wrap text-xs leading-relaxed">{askReply.answer}</div>
            {askReply.redirect_actions?.length > 0 && (
              <ul className="mt-2 list-disc list-inside text-xs space-y-0.5">
                {askReply.redirect_actions.map((a: string) => <li key={a}>{a}</li>)}
              </ul>
            )}
            {askReply.citations?.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1">
                {askReply.citations.map((c: string) => (
                  <span key={c} className="inline-flex items-center gap-1 font-mono text-[10px] bg-white border border-slate-300 rounded px-1.5 py-0.5">
                    <BookOpen className="w-2.5 h-2.5" /> {c}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Generated Officer Questions */}
      <div className="space-y-3">
        {questions.map((q) => (
          <div key={q.question_id} className="card p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs text-slate-500">{q.question_id}</span>
                <span className={`badge ${statusColorClass(q.priority)}`}>{q.priority}</span>
                <span className="badge bg-slate-100 text-slate-700">{q.topic}</span>
              </div>
              <span className={`badge ${statusColorClass(q.resolution_status)}`}>{q.resolution_status}</span>
            </div>
            <p className="text-sm font-semibold text-slate-900">{q.question_text}</p>
            <div className="text-xs text-slate-600 space-y-0.5">
              <div><strong>Reason for asking:</strong> {q.reason_for_asking}</div>
              <div><strong>Uncertainty:</strong> {q.uncertainty_reason}</div>
              <div><strong>Source Ref:</strong> <span className="font-mono">{q.related_transaction_id || q.source_document_id || q.source_ref || "Case-level"}</span></div>
            </div>
            {q.responses && q.responses.length > 0 && (
              <div className="rounded bg-[#F2F7F4] border border-[#CBE0D3] p-2.5 text-xs space-y-1">
                {q.responses.map((r) => (
                  <div key={r.response_id}><strong>{r.responded_by}:</strong> {r.response_text} <span className="text-slate-400">({r.created_at})</span></div>
                ))}
              </div>
            )}
            <div className="flex gap-2">
              <input
                className="input flex-1 text-xs py-1.5"
                placeholder="Record applicant/officer clarification response…"
                value={drafts[q.question_id] || ""}
                onChange={(e) => setDrafts((d) => ({ ...d, [q.question_id]: e.target.value }))}
              />
              <button onClick={() => submitAnswer(q.question_id)} className="btn-primary text-xs py-1.5">Record Answer</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
