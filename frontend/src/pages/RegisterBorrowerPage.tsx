import React, { useState } from "react";
import { UserPlus } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";

export const RegisterBorrowerPage: React.FC = () => {
  const { setSelectedBorrowerId, setActivePage, triggerRefresh, toast } = useApp();
  const [form, setForm] = useState({
    name: "",
    contact_identifier: "XXXXXX9999",
    village: "",
    district: "",
    state: "Andhra Pradesh",
    occupation: "",
    activity_type: "Dairy & Farming",
    agriculture_activity: "",
    dairy_activity: "",
    operating_period: "",
    declared_activities: "",
    record_period_start: "2026-01-01",
    record_period_end: "2026-06-30",
    declared_monthly_inflow: "",
    officer_remarks: "",
  });
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim() || !form.occupation.trim()) {
      toast("Borrower name and occupation are required.", "warning");
      return;
    }
    setSubmitting(true);
    try {
      const created = await api.createBorrower({
        ...form,
        declared_activities: form.declared_activities
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      toast(`Registered fictional borrower ${created.borrower_id} (${created.name}).`, "success");
      setSelectedBorrowerId(created.borrower_id);
      triggerRefresh();
      setActivePage("upload");
    } catch (err) {
      toast(`Registration failed: ${(err as Error).message}`, "error");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-[#1B2430]">New Fictional Borrower Registration</h1>
        <p className="text-sm text-slate-500">
          Do NOT enter real Aadhaar, PAN, phone numbers, or bank account numbers. Use fictional masked identifiers only.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="card p-6 space-y-5">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="label">Borrower Name (Fictional) *</label>
            <input className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Narayana Swamy" />
          </div>
          <div>
            <label className="label">Masked Contact Identifier</label>
            <input className="input" value={form.contact_identifier} onChange={(e) => setForm({ ...form, contact_identifier: e.target.value })} />
          </div>
          <div>
            <label className="label">Village (Fictional)</label>
            <input className="input" value={form.village} onChange={(e) => setForm({ ...form, village: e.target.value })} placeholder="e.g. Amalapuram Rural" />
          </div>
          <div>
            <label className="label">District</label>
            <input className="input" value={form.district} onChange={(e) => setForm({ ...form, district: e.target.value })} placeholder="e.g. Konaseema" />
          </div>
          <div>
            <label className="label">Occupation *</label>
            <input className="input" required value={form.occupation} onChange={(e) => setForm({ ...form, occupation: e.target.value })} placeholder="e.g. Dairy Farmer / Shop Owner" />
          </div>
          <div>
            <label className="label">Activity Type *</label>
            <select className="input" value={form.activity_type} onChange={(e) => setForm({ ...form, activity_type: e.target.value })}>
              <option>Dairy & Farming</option>
              <option>Dairy</option>
              <option>Agriculture</option>
              <option>Retail</option>
              <option>Vendor</option>
              <option>Tailoring</option>
              <option>Transport</option>
              <option>Repair</option>
              <option>Small Trader</option>
            </select>
          </div>
          <div>
            <label className="label">Agriculture Activity (optional)</label>
            <input className="input" value={form.agriculture_activity} onChange={(e) => setForm({ ...form, agriculture_activity: e.target.value })} placeholder="e.g. Paddy (2 acres)" />
          </div>
          <div>
            <label className="label">Dairy Activity (optional)</label>
            <input className="input" value={form.dairy_activity} onChange={(e) => setForm({ ...form, dairy_activity: e.target.value })} placeholder="e.g. 2 buffaloes" />
          </div>
          <div>
            <label className="label">Record Period Start</label>
            <input className="input" type="date" value={form.record_period_start} onChange={(e) => setForm({ ...form, record_period_start: e.target.value })} />
          </div>
          <div>
            <label className="label">Record Period End</label>
            <input className="input" type="date" value={form.record_period_end} onChange={(e) => setForm({ ...form, record_period_end: e.target.value })} />
          </div>
          <div>
            <label className="label">Operating Period</label>
            <input className="input" value={form.operating_period} onChange={(e) => setForm({ ...form, operating_period: e.target.value })} placeholder="e.g. 4 years" />
          </div>
          <div>
            <label className="label">Declared Monthly Inflow (Ref Only, INR)</label>
            <input className="input" type="number" step="0.01" value={form.declared_monthly_inflow} onChange={(e) => setForm({ ...form, declared_monthly_inflow: e.target.value })} placeholder="e.g. 22000" />
          </div>
        </div>
        <div>
          <label className="label">Declared Financial Activities (comma separated)</label>
          <input className="input" value={form.declared_activities} onChange={(e) => setForm({ ...form, declared_activities: e.target.value })} placeholder="e.g. Milk sales, Paddy harvest sales" />
        </div>
        <div>
          <label className="label">Officer Remarks</label>
          <textarea className="input h-20" value={form.officer_remarks} onChange={(e) => setForm({ ...form, officer_remarks: e.target.value })} />
        </div>
        <div className="flex justify-end gap-2">
          <button type="button" onClick={() => setActivePage("borrowers")} className="btn-secondary">Cancel</button>
          <button type="submit" disabled={submitting} className="btn-primary">
            <UserPlus className="w-4 h-4" /> {submitting ? "Creating…" : "Create Borrower & Proceed to Upload"}
          </button>
        </div>
      </form>
    </div>
  );
};
