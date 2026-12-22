import React, { useEffect, useState } from "react";
import { RefreshCw, CheckCircle2, AlertTriangle } from "lucide-react";
import { api, authDownloadUrl } from "../api/client";
import { useApp } from "../context/AppContext";
import type { DocumentRecord, ExtractedLine } from "../types/domain";
import { formatINR, statusColorClass } from "../utils/format";

export const OcrPage: React.FC = () => {
  const { selectedBorrowerId, refreshKey, triggerRefresh, toast } = useApp();
  const [docs, setDocs] = useState<DocumentRecord[]>([]);
  const [selectedDocId, setSelectedDocId] = useState<string>("");
  const [detail, setDetail] = useState<any>(null);
  const [editingLine, setEditingLine] = useState<{ id: string; text: string } | null>(null);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.listDocuments(selectedBorrowerId).then((list) => {
      setDocs(list);
      if (list.length > 0 && !list.some((d) => d.document_id === selectedDocId)) {
        setSelectedDocId(list[0].document_id);
      } else if (list.length === 0) {
        setSelectedDocId("");
        setDetail(null);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, refreshKey]);

  useEffect(() => {
    if (!selectedDocId) return;
    api.getDocument(selectedDocId).then(setDetail).catch(() => {});
  }, [selectedDocId, refreshKey]);

  const doc = detail?.document;
  const isImage = doc && [".png", ".jpg", ".jpeg", ".webp"].includes(doc.file_ext);
  const isPdf = doc && doc.file_ext === ".pdf";

  const saveCorrection = async () => {
    if (!editingLine) return;
    try {
      await api.correctExtractedText(editingLine.id, editingLine.text);
      toast("Manual correction saved. Original text preserved separately.", "success");
      setEditingLine(null);
      const updated = await api.getDocument(selectedDocId);
      setDetail(updated);
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">OCR & Document Extraction Centre</h1>
          <p className="text-sm text-slate-500">Side-by-side inspection preserving original source text and handwritten uncertainty flags.</p>
        </div>
        <select className="input w-72" value={selectedDocId} onChange={(e) => setSelectedDocId(e.target.value)}>
          {docs.map((d) => (
            <option key={d.document_id} value={d.document_id}>
              {d.original_filename} ({d.processing_status})
            </option>
          ))}
        </select>
      </div>

      {doc && (
        <div className="card p-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <span className="font-mono font-semibold text-[#1E3A5F]">{doc.document_id}</span>
            <span className={`badge ${statusColorClass(doc.processing_status)}`}>{doc.processing_status}</span>
            <span className="text-slate-600">Engine: <strong>{doc.ocr_engine_used}</strong></span>
            <span className="text-slate-600">Confidence: <strong>{doc.ocr_confidence !== null ? `${Math.round(doc.ocr_confidence * 100)}%` : "—"}</strong></span>
            <span className="text-slate-600">Lang: <strong className="uppercase">{doc.language_detected}</strong></span>
          </div>
          <div className="flex items-center gap-2">
            <button onClick={async () => { await api.reprocessDoc(doc.document_id); toast("Document reprocessed.", "success"); triggerRefresh(); }} className="btn-secondary text-xs py-1.5">
              <RefreshCw className="w-3.5 h-3.5" /> Reprocess
            </button>
            <button onClick={async () => { await api.setDocStatus(doc.document_id, "APPROVED"); toast("Extraction approved.", "success"); triggerRefresh(); }} className="btn-success text-xs py-1.5">
              <CheckCircle2 className="w-3.5 h-3.5" /> Approve
            </button>
            <button onClick={async () => { await api.setDocStatus(doc.document_id, "UNREADABLE"); toast("Marked unreadable for officer review.", "warning"); triggerRefresh(); }} className="btn-danger text-xs py-1.5">
              <AlertTriangle className="w-3.5 h-3.5" /> Mark Unreadable
            </button>
          </div>
        </div>
      )}

      {doc ? (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          {/* LEFT: Original Source Preview */}
          <div className="card p-4 flex flex-col min-h-[480px]">
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-3">
              Original Source Document — {doc.original_filename}
            </div>
            {isImage && (
              <div className="bg-slate-100 rounded-lg p-2 flex-1 flex items-center justify-center overflow-auto">
                <img src={authDownloadUrl(`/api/documents/${doc.document_id}/file`)} alt={doc.original_filename} className="max-w-full rounded border border-[#D0D5DD]" />
              </div>
            )}
            {isPdf && (
              <iframe title={doc.original_filename} src={authDownloadUrl(`/api/documents/${doc.document_id}/file`)} className="w-full flex-1 min-h-[440px] rounded border border-[#E1E4E8]" />
            )}
            {!isImage && !isPdf && (
              <div className="bg-[#F1F3F6] text-[#1B2430] font-mono text-xs p-4 rounded-lg flex-1 overflow-auto whitespace-pre-wrap">
                {(detail.extracted_lines || []).map((l: ExtractedLine) => l.original_text).join("\n") || "No text content preview."}
              </div>
            )}
          </div>

          {/* RIGHT: Extracted Lines & Structured Transactions */}
          <div className="space-y-4">
            <div className="card p-4">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-3">
                Extracted Text Lines ({detail.extracted_lines?.length || 0}) — Original Preserved
              </div>
              <div className="space-y-2 max-h-64 overflow-y-auto">
                {(detail.extracted_lines || []).map((l: ExtractedLine) => (
                  <div key={l.text_id} className="rounded-lg border border-slate-200 p-2.5 text-xs">
                    <div className="flex items-center justify-between text-slate-500 mb-1">
                      <span className="font-mono">{l.line_ref}</span>
                      <div className="flex items-center gap-2">
                        <span className="uppercase">{l.detected_language}</span>
                        <span className={`font-semibold ${l.confidence < 0.7 ? "text-[#7A5518]" : "text-[#1E5C3A]"}`}>
                          {Math.round(l.confidence * 100)}%
                        </span>
                        <button onClick={() => setEditingLine({ id: l.text_id, text: l.corrected_text || l.original_text })} className="text-[#1E3A5F] hover:underline">
                          Correct
                        </button>
                      </div>
                    </div>
                    <div className="text-slate-900 font-medium">{l.original_text}</div>
                    {l.corrected_text && (
                      <div className="mt-1 text-[#1E5C3A]">Corrected: <strong>{l.corrected_text}</strong></div>
                    )}
                    {l.normalised_english !== l.original_text && (
                      <div className="mt-1 text-slate-500 italic">English gloss: {l.normalised_english}</div>
                    )}
                  </div>
                ))}
              </div>

              {editingLine && (
                <div className="mt-3 p-3 rounded-lg bg-[#EEF2F7] border border-[#D3DCE8] space-y-2">
                  <label className="label">Manual Correction (Original Remains Unchanged)</label>
                  <input className="input" value={editingLine.text} onChange={(e) => setEditingLine({ ...editingLine, text: e.target.value })} />
                  <div className="flex gap-2 justify-end">
                    <button onClick={() => setEditingLine(null)} className="btn-secondary text-xs py-1">Cancel</button>
                    <button onClick={saveCorrection} className="btn-primary text-xs py-1">Save Correction</button>
                  </div>
                </div>
              )}
            </div>

            <div className="card p-4">
              <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 mb-3">
                Structured Transactions Extracted ({detail.transactions?.length || 0})
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="text-left text-slate-500 border-b border-slate-200">
                    <tr>
                      <th className="py-1.5 pr-2">Date</th>
                      <th className="py-1.5 pr-2">Description</th>
                      <th className="py-1.5 pr-2">Amount</th>
                      <th className="py-1.5">Ref</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(detail.transactions || []).map((t: any) => (
                      <tr key={t.transaction_id}>
                        <td className="py-1.5 pr-2 font-mono">{t.txn_date || <span className="text-[#8A2C2C]">MISSING</span>}</td>
                        <td className="py-1.5 pr-2">{t.original_description}</td>
                        <td className="py-1.5 pr-2 font-semibold">{formatINR(t.amount_decimal)}</td>
                        <td className="py-1.5 font-mono text-slate-500">{t.reference_id || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="card p-8 text-center text-slate-500">Select or upload a document to inspect OCR extraction.</div>
      )}
    </div>
  );
};
