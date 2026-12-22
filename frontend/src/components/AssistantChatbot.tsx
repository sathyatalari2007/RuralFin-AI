import React, { useEffect, useRef, useState } from "react";
import {
  MessageSquare,
  X,
  Send,
  Trash2,
  Shield,
  BookOpen,
  Maximize2,
  Minimize2,
  ArrowUpRight,
} from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import type { NavPage } from "../types/domain";

interface ChatMessage {
  message_id: string;
  borrower_id?: string | null;
  role: "user" | "assistant";
  content: string;
  refused?: boolean;
  violation_type?: string | null;
  citations?: string[];
  evidence_refs?: Array<{ type: string; id: string; label: string }>;
  redirect_actions?: string[];
  suggested_followups?: string[];
  mode_used?: string;
  created_at: string;
}

const QUICK_PROMPTS = [
  { label: "Cash flow summary", text: "Summarize the cash flow totals and non-business inflows" },
  { label: "Reconciliation checks", text: "What are the duplicate matches and transfers?" },
  { label: "Missing months & gaps", text: "Which months are missing and what evidence gaps exist?" },
  { label: "Unclassified entries", text: "List UNKNOWN or unclear handwritten transactions" },
  { label: "Telugu term lookup", text: 'What does "పాలు అమ్మిన డబ్బులు" mean?' },
  { label: "Boundary check", text: "Calculate credit score for this borrower", danger: true },
];

function renderRichText(text: string) {
  const lines = text.split("\n");
  return lines.map((line, i) => {
    const isBullet = line.trimStart().startsWith("- ");
    const clean = isBullet ? line.trimStart().slice(2) : line;
    const segments = clean.split(/(\*\*[^*]+\*\*|`[^`]+`|_[^_]+_)/g);
    const rendered = segments.map((seg, j) => {
      if (seg.startsWith("**") && seg.endsWith("**")) {
        return <strong key={j} className="font-semibold text-[#1B2430]">{seg.slice(2, -2)}</strong>;
      }
      if (seg.startsWith("`") && seg.endsWith("`")) {
        return <code key={j} className="rounded bg-[#F1F3F6] px-1 py-0.5 font-mono text-[11px] text-[#344054]">{seg.slice(1, -1)}</code>;
      }
      if (seg.startsWith("_") && seg.endsWith("_") && seg.length > 2) {
        return <em key={j} className="italic text-[#5B6472]">{seg.slice(1, -1)}</em>;
      }
      return <React.Fragment key={j}>{seg}</React.Fragment>;
    });
    if (isBullet) {
      return (
        <div key={i} className="flex gap-1.5 pl-1">
          <span className="text-[#1E3A5F] font-semibold">•</span>
          <span className="flex-1">{rendered}</span>
        </div>
      );
    }
    if (!line.trim()) return <div key={i} className="h-1.5" />;
    return <div key={i}>{rendered}</div>;
  });
}

export const AssistantChatbot: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, setActivePage, toast, refreshKey } = useApp();
  const [open, setOpen] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open || !selectedBorrowerId) return;
    api.getChatMessages(selectedBorrowerId).then(setMessages).catch(() => {});
  }, [open, selectedBorrowerId, refreshKey]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending, open]);

  const sendMessage = async (textOverride?: string) => {
    const q = (textOverride ?? input).trim();
    if (!q || sending) return;
    setSending(true);
    setInput("");
    const tempId = `temp-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      {
        message_id: tempId,
        borrower_id: selectedBorrowerId,
        role: "user",
        content: q,
        created_at: new Date().toISOString(),
      },
    ]);
    try {
      const reply = await api.askAssistant(q, selectedBorrowerId);
      setMessages((prev) => [...prev, reply]);
      if (reply.refused) {
        toast("Request blocked by policy boundary (evidence review only).", "warning");
      }
    } catch (err) {
      toast(`Assistant error: ${(err as Error).message}`, "error");
      setMessages((prev) => prev.filter((m) => m.message_id !== tempId));
    } finally {
      setSending(false);
    }
  };

  const clearHistory = async () => {
    try {
      await api.clearChatMessages(selectedBorrowerId);
      setMessages([]);
      toast(`Cleared query history for ${selectedBorrowerId}.`, "info");
    } catch (err) {
      toast((err as Error).message, "error");
    }
  };

  const jumpToPage = (page: NavPage) => {
    setActivePage(page);
  };

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        aria-label="Open Evidence Desk Assistant"
        className="fixed bottom-5 right-5 z-40 flex items-center gap-2 rounded-md bg-white px-3.5 py-2.5 text-xs font-semibold text-[#1E3A5F] shadow-md border border-[#D0D5DD] hover:bg-[#EEF2F7] transition"
      >
        <MessageSquare className="w-4 h-4 text-[#1E3A5F]" />
        <span>Evidence Desk</span>
      </button>
    );
  }

  return (
    <div
      className={`fixed z-40 flex flex-col bg-white border border-[#D0D5DD] shadow-lg rounded-md overflow-hidden transition-all ${
        expanded
          ? "inset-6"
          : "bottom-5 right-5 w-[calc(100vw-2.5rem)] sm:w-[420px] h-[600px] max-h-[calc(100vh-3rem)]"
      }`}
    >
      {/* Calm White Header with Hairline Border */}
      <div className="bg-white border-b border-[#E1E4E8] px-4 py-3 flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="text-sm font-semibold text-[#1B2430] leading-tight">Evidence Desk Assistant</div>
          <div className="text-[11px] text-[#5B6472] truncate mt-0.5">
            Active file: <span className="font-mono font-semibold text-[#1E3A5F]">{selectedBorrowerId}</span>
            {selectedBorrower ? ` · ${selectedBorrower.name}` : ""}
          </div>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <button
            onClick={clearHistory}
            title="Clear history for active file"
            className="p-1.5 rounded text-[#5B6472] hover:bg-[#F3F4F6] hover:text-[#1B2430]"
          >
            <Trash2 className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() => setExpanded((e) => !e)}
            title={expanded ? "Restore size" : "Expand"}
            className="p-1.5 rounded text-[#5B6472] hover:bg-[#F3F4F6] hover:text-[#1B2430]"
          >
            {expanded ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
          </button>
          <button
            onClick={() => setOpen(false)}
            title="Close"
            className="p-1.5 rounded text-[#5B6472] hover:bg-[#F3F4F6] hover:text-[#1B2430]"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* Subtle Policy Strip */}
      <div className="bg-[#F9FAFB] border-b border-[#E1E4E8] px-3.5 py-1.5 text-[11px] text-[#5B6472] flex items-center gap-1.5">
        <Shield className="w-3 h-3 text-[#1E3A5F] shrink-0" />
        <span className="truncate">Read-only evidence lookup · No credit scoring or lending verdicts</span>
      </div>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto p-3.5 space-y-3 bg-[#F6F7F9]">
        {messages.length === 0 && (
          <div className="space-y-3 pt-1">
            <div className="rounded-md bg-white border border-[#E1E4E8] p-3.5 text-xs text-[#4B5563] space-y-1">
              <div className="font-semibold text-[#1B2430]">Query active borrower evidence</div>
              <p className="leading-relaxed">
                Look up exact cash-flow totals, reconciliation items, missing months, unclassified entries, Telugu note glosses, or policy citations for <strong>{selectedBorrowerId}</strong>.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {QUICK_PROMPTS.map((qp) => (
                <button
                  key={qp.label}
                  onClick={() => void sendMessage(qp.text)}
                  className={`rounded px-2.5 py-1 text-[11px] font-medium border transition ${
                    qp.danger
                      ? "bg-[#FAF2F2] border-[#E5C9C9] text-[#8A2C2C] hover:bg-[#F5E4E4]"
                      : "bg-white border-[#D0D5DD] text-[#344054] hover:bg-[#EEF2F7] hover:border-[#B6C5D8] hover:text-[#1E3A5F]"
                  }`}
                >
                  {qp.label}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) => (
          <div key={m.message_id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[92%] rounded-md px-3.5 py-2.5 text-xs leading-relaxed border ${
                m.role === "user"
                  ? "bg-[#1E3A5F] border-[#1E3A5F] text-white"
                  : m.refused
                  ? "bg-[#FAF2F2] border-[#E5C9C9] text-[#8A2C2C]"
                  : "bg-white border-[#E1E4E8] text-[#344054]"
              }`}
            >
              {m.role === "assistant" && m.refused && (
                <div className="flex items-center gap-1.5 font-semibold text-[#8A2C2C] mb-1">
                  <Shield className="w-3.5 h-3.5" />
                  Request Refused ({m.violation_type || "POLICY_BOUNDARY"})
                </div>
              )}

              <div className="space-y-1">{m.role === "user" ? m.content : renderRichText(m.content)}</div>

              {m.role === "assistant" && m.refused && (
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  <button onClick={() => jumpToPage("cashflow")} className="inline-flex items-center gap-1 rounded bg-white border border-[#E5C9C9] px-2 py-0.5 text-[10px] font-medium text-[#8A2C2C] hover:bg-[#F5E4E4]">
                    Cash Flow <ArrowUpRight className="w-2.5 h-2.5" />
                  </button>
                  <button onClick={() => jumpToPage("reconciliation")} className="inline-flex items-center gap-1 rounded bg-white border border-[#E5C9C9] px-2 py-0.5 text-[10px] font-medium text-[#8A2C2C] hover:bg-[#F5E4E4]">
                    Reconciliation <ArrowUpRight className="w-2.5 h-2.5" />
                  </button>
                  <button onClick={() => jumpToPage("gaps")} className="inline-flex items-center gap-1 rounded bg-white border border-[#E5C9C9] px-2 py-0.5 text-[10px] font-medium text-[#8A2C2C] hover:bg-[#F5E4E4]">
                    Exceptions <ArrowUpRight className="w-2.5 h-2.5" />
                  </button>
                  <button onClick={() => jumpToPage("queries")} className="inline-flex items-center gap-1 rounded bg-white border border-[#E5C9C9] px-2 py-0.5 text-[10px] font-medium text-[#8A2C2C] hover:bg-[#F5E4E4]">
                    Officer Queries <ArrowUpRight className="w-2.5 h-2.5" />
                  </button>
                </div>
              )}

              {m.role === "assistant" && ((m.citations && m.citations.length > 0) || (m.evidence_refs && m.evidence_refs.length > 0)) && (
                <div className="mt-2 pt-2 border-t border-[#EFF1F4] flex flex-wrap gap-1">
                  {(m.citations || []).map((c) => (
                    <button
                      key={c}
                      onClick={() => jumpToPage("knowledge")}
                      className="inline-flex items-center gap-1 rounded bg-[#EEF2F7] border border-[#D3DCE8] px-1.5 py-0.5 font-mono text-[10px] text-[#1E3A5F] hover:bg-[#E1E8F0]"
                    >
                      <BookOpen className="w-2.5 h-2.5" /> {c}
                    </button>
                  ))}
                  {(m.evidence_refs || []).slice(0, 4).map((ref) => (
                    <button
                      key={`${ref.type}:${ref.id}`}
                      onClick={() => jumpToPage(ref.type === "doc" ? "ocr" : "classification")}
                      className="rounded bg-[#F3F4F6] border border-[#E1E4E8] px-1.5 py-0.5 font-mono text-[10px] text-[#4B5563] hover:bg-[#E5E7EB]"
                    >
                      {ref.id}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        ))}

        {sending && (
          <div className="flex justify-start">
            <div className="rounded-md bg-white border border-[#E1E4E8] px-3 py-2 text-xs text-[#5B6472]">
              Retrieving records…
            </div>
          </div>
        )}
        <div ref={endRef} />
      </div>

      {/* Input Footer */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void sendMessage();
        }}
        className="border-t border-[#E1E4E8] bg-white p-2.5 flex items-center gap-2"
      >
        <input
          className="input flex-1 text-xs py-2"
          placeholder={`Query file ${selectedBorrowerId}…`}
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button type="submit" disabled={sending || !input.trim()} className="btn-primary px-3 py-2">
          <Send className="w-3.5 h-3.5" />
        </button>
      </form>
    </div>
  );
};
