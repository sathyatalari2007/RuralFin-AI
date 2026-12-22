import React, { useEffect, useState } from "react";
import { Upload, FileText, Trash2, ScanText } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";
import { DOC_TYPES, statusColorClass } from "../utils/format";
import type { DocumentRecord } from "../types/domain";

export const UploadPage: React.FC = () => {
  const { selectedBorrowerId, selectedBorrower, refreshKey, triggerRefresh, setActivePage, toast } = useApp();
  const [docs, setDocs] = useState<DocumentRecord[]>([]);
  const [pendingFiles, setPendingFiles] = useState<File[]>([]);
  const [category, setCategory] = useState<string>("unknown_document");
  const [uploading, setUploading] = useState(false);

  useEffect(() => {
    if (!selectedBorrowerId) return;
    api.listDocuments(selectedBorrowerId).then(setDocs).catch((e) => toast(e.message, "error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBorrowerId, refreshKey]);

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const files = Array.from(e.dataTransfer.files);
    setPendingFiles((prev) => [...prev, ...files]);
  };

  const handleUpload = async () => {
    if (!pendingFiles.length || !selectedBorrowerId) return;
    setUploading(true);
    try {
      const res = await api.uploadDocuments(selectedBorrowerId, pendingFiles, category, true);
      const okCount = (res.uploaded || []).filter((u: any) => u.status !== "FAILED").length;
      toast(`Uploaded & processed ${okCount}/${pendingFiles.length} document(s) for ${selectedBorrowerId}.`, "success");
      setPendingFiles([]);
      triggerRefresh();
    } catch (e) {
      toast(`Upload error: ${(e as Error).message}`, "error");
    } finally {
      setUploading(false);
    }
  };

  const changeDocCategory = async (docId: string, cat: string) => {
    try {
      await api.updateDocCategory(docId, cat);
      toast("Document category updated.", "success");
      triggerRefresh();
    } catch (e) {
      toast((e as Error).message, "error");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-[#1B2430]">Document Upload Centre</h1>
          <p className="text-sm text-slate-500">
            Active borrower: <strong>{selectedBorrowerId} ({selectedBorrower?.name})</strong> · Supports PDF, JPG, PNG, WEBP, CSV, TXT, DOC, DOCX, XLS, XLSX.
          </p>
        </div>
        <button onClick={() => setActivePage("ocr")} className="btn-secondary">
          <ScanText className="w-4 h-4" /> Inspect OCR Results
        </button>
      </div>

      {/* Dropzone */}
      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={onDrop}
        className="card p-8 border-2 border-dashed border-slate-300 bg-slate-50/70 text-center space-y-4"
      >
        <div className="mx-auto h-12 w-12 rounded-full bg-[#E6ECF3] text-[#1E3A5F] flex items-center justify-center">
          <Upload className="w-6 h-6" />
        </div>
        <div>
          <p className="text-sm font-semibold text-slate-800">Drag & drop synthetic financial documents here</p>
          <p className="text-xs text-slate-500 mt-1">Bank statements, passbooks, cashbooks, UPI summaries, invoices, Telugu notes, handwritten scans (max 15 MB each)</p>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-3">
          <label className="btn-secondary cursor-pointer">
            Browse Files
            <input
              type="file"
              multiple
              className="hidden"
              accept=".pdf,.jpg,.jpeg,.png,.webp,.csv,.txt,.doc,.docx,.xls,.xlsx"
              onChange={(e) => {
                if (e.target.files) setPendingFiles((prev) => [...prev, ...Array.from(e.target.files!)]);
              }}
            />
          </label>
          <select className="input w-52" value={category} onChange={(e) => setCategory(e.target.value)}>
            {DOC_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <button onClick={handleUpload} disabled={uploading || !pendingFiles.length} className="btn-primary">
            {uploading ? "Uploading & Extracting…" : `Upload & Process (${pendingFiles.length})`}
          </button>
        </div>

        {pendingFiles.length > 0 && (
          <div className="max-w-xl mx-auto text-left divide-y divide-slate-200 bg-white rounded-lg border border-slate-200">
            {pendingFiles.map((f, idx) => (
              <div key={`${f.name}-${idx}`} className="px-3 py-2 flex items-center justify-between text-xs">
                <span className="font-medium text-slate-800 truncate">{f.name} ({Math.round(f.size / 1024)} KB)</span>
                <button
                  onClick={() => setPendingFiles((prev) => prev.filter((_, i) => i !== idx))}
                  className="text-[#8A2C2C] hover:text-[#8A2C2C]"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Document Inventory Table */}
      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-200 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Document Inventory ({docs.length})</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs uppercase text-slate-500 border-b border-slate-200">
              <tr>
                <th className="px-4 py-2.5">Doc ID</th>
                <th className="px-4 py-2.5">Filename</th>
                <th className="px-4 py-2.5">Document Type</th>
                <th className="px-4 py-2.5">OCR Engine</th>
                <th className="px-4 py-2.5">Conf</th>
                <th className="px-4 py-2.5">Lang</th>
                <th className="px-4 py-2.5">Txns</th>
                <th className="px-4 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {docs.map((d) => (
                <tr key={d.document_id} className="hover:bg-slate-50">
                  <td className="px-4 py-2.5 font-mono text-xs text-[#1E3A5F]">{d.document_id}</td>
                  <td className="px-4 py-2.5">
                    <div className="flex items-center gap-2 font-medium text-slate-900">
                      <FileText className="w-4 h-4 text-slate-400" />
                      <span>{d.original_filename}</span>
                    </div>
                  </td>
                  <td className="px-4 py-2.5">
                    <select
                      className="rounded border border-slate-300 text-xs px-2 py-1"
                      value={d.document_category}
                      onChange={(e) => changeDocCategory(d.document_id, e.target.value)}
                    >
                      {DOC_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
                    </select>
                  </td>
                  <td className="px-4 py-2.5 text-xs text-slate-600">{d.ocr_engine_used || "—"}</td>
                  <td className="px-4 py-2.5 text-xs font-semibold">{d.ocr_confidence !== null ? `${Math.round(d.ocr_confidence * 100)}%` : "—"}</td>
                  <td className="px-4 py-2.5 text-xs uppercase">{d.language_detected}</td>
                  <td className="px-4 py-2.5 text-xs font-semibold">{d.extracted_txn_count ?? 0}</td>
                  <td className="px-4 py-2.5"><span className={`badge ${statusColorClass(d.processing_status)}`}>{d.processing_status}</span></td>
                </tr>
              ))}
              {docs.length === 0 && (
                <tr><td colSpan={8} className="px-4 py-8 text-center text-slate-500">No documents uploaded yet for this borrower.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
