import React, { useEffect, useState } from "react";
import { BookOpen, Search, Plus } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { statusColorClass } from "../utils/format";

export const KnowledgePage: React.FC = () => {
  const { toast } = useApp();
  const [docs, setDocs] = useState<any[]>([]);
  const [query, setQuery] = useState("");
  const [includeSuperseded, setIncludeSuperseded] = useState(false);
  const [results, setResults] = useState<any[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [newDoc, setNewDoc] = useState({ doc_code: "KB-006", title: "", version: "v1", content: "## R-NEW-01: Rule Heading\nRule guidance text here." });

  const load = () => api.listKnowledge().then(setDocs).catch((e) => toast(e.message, "error"));
  useEffect(() => { load(); }, []);

  const search = async () => {
    if (!query.trim()) return;
    const res = await api.searchKnowledge(query, includeSuperseded);
    setResults(res);
  };

  const addDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.addKnowledge(newDoc);
      toast(`Indexed ${res.kb_doc_id} (${res.chunks_indexed} chunks).`, "success");
      setShowAdd(false);
      load();
    } catch (err) {
      toast((err as Error).message, "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">Cited RAG Knowledge Base</h1>
          <p className="text-sm text-slate-500">Versioned simulated bank policy documents. Active retrieval strictly excludes SUPERSEDED versions.</p>
        </div>
        <button onClick={() => setShowAdd(!showAdd)} className="btn-primary">
          <Plus className="w-4 h-4" /> Add Policy Document
        </button>
      </div>

      {/* Live RAG Search */}
      <div className="card p-5 space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[240px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5 pointer-events-none" />
            <input className="input pl-10" placeholder="Test hybrid vector retrieval (e.g. 'deposits over 10000' or 'palu dabbulu')…" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && search()} />
          </div>
          <label className="flex items-center gap-1.5 text-xs text-slate-600">
            <input type="checkbox" checked={includeSuperseded} onChange={(e) => setIncludeSuperseded(e.target.checked)} />
            Include SUPERSEDED (audit mode)
          </label>
          <button onClick={search} className="btn-primary">Retrieve Rules</button>
        </div>
        {results.length > 0 && (
          <div className="space-y-2 pt-2">
            {results.map((r) => (
              <div key={r.chunk_id} className={`rounded-lg border p-3 text-xs ${r.status === "SUPERSEDED" ? "bg-[#FAF2F2] border-[#E5C9C9]" : "bg-[#F4F6F9] border-[#D3DCE8]"}`}>
                <div className="flex items-center justify-between mb-1">
                  <span className="font-mono font-bold text-[#1E3A5F]">{r.citation} — {r.heading}</span>
                  <div className="flex items-center gap-2">
                    <span className={`badge ${statusColorClass(r.status)}`}>{r.status}</span>
                    <span className="font-mono text-slate-500">score: {r.score}</span>
                  </div>
                </div>
                <div className="text-slate-700">{r.content}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      {showAdd && (
        <form onSubmit={addDoc} className="card p-5 space-y-3 border-[#B6C5D8]">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input className="input" placeholder="Doc Code (KB-006)" value={newDoc.doc_code} onChange={(e) => setNewDoc({ ...newDoc, doc_code: e.target.value })} required />
            <input className="input" placeholder="Document Title" value={newDoc.title} onChange={(e) => setNewDoc({ ...newDoc, title: e.target.value })} required />
            <input className="input" placeholder="Version (v1)" value={newDoc.version} onChange={(e) => setNewDoc({ ...newDoc, version: e.target.value })} required />
          </div>
          <textarea className="input h-32 font-mono text-xs" value={newDoc.content} onChange={(e) => setNewDoc({ ...newDoc, content: e.target.value })} required />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setShowAdd(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Index Document</button>
          </div>
        </form>
      )}

      {/* Versioned Document Cards */}
      <div className="space-y-4">
        {docs.map((d) => (
          <div key={d.doc_code} className="card p-5 space-y-3">
            <div className="flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-[#1E3A5F]" />
              <span className="font-mono font-bold text-[#1E3A5F]">{d.doc_code}</span>
              <h2 className="text-base font-bold text-slate-900">{d.title}</h2>
              <span className="badge bg-slate-100 text-slate-600">SIMULATED</span>
            </div>
            <div className="space-y-3">
              {d.versions.map((v: any) => (
                <div key={v.kb_doc_id} className={`rounded-lg border p-3.5 ${v.status === "SUPERSEDED" ? "bg-slate-50 border-slate-300 opacity-75" : "bg-white border-[#CBE0D3]"}`}>
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold">{v.kb_doc_id}</span>
                      <span className={`badge ${statusColorClass(v.status)}`}>{v.status}</span>
                      {v.superseded_by && <span className="text-xs text-[#8A2C2C]">Replaced by {v.superseded_by}</span>}
                    </div>
                    <span className="text-xs text-slate-500">Effective: {v.effective_date}</span>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                    {v.chunks.map((c: any) => (
                      <div key={c.chunk_id} className="rounded bg-slate-50 p-2 text-xs">
                        <div className="font-mono font-bold text-slate-800">{c.rule_id}: {c.heading}</div>
                        <div className="text-slate-600 mt-0.5">{c.content}</div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
