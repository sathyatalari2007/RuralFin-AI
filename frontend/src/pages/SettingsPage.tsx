import React, { useEffect, useState } from "react";
import { ShieldCheck, Users } from "lucide-react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";

export const SettingsPage: React.FC = () => {
  const { member: current } = useApp();
  const [settings, setSettings] = useState<any>(null);
  const [members, setMembers] = useState<any[]>([]);

  useEffect(() => {
    api.getSettings().then(setSettings).catch(() => {});
    api.listMembers().then(setMembers).catch(() => {});
  }, []);

  if (!settings) return <div className="p-8 text-xs text-[#5B6472]">Loading security configuration…</div>;

  return (
    <div className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-[#1B2430]">Security &amp; Access Management</h1>
        <p className="text-xs text-[#5B6472] mt-0.5">
          Restricted cooperative bank portal — strictly 8 pre-registered members with hashed credentials and revocable sessions.
        </p>
      </div>

      {/* Authorized Members Roster */}
      <div className="card overflow-hidden">
        <div className="px-5 py-3 border-b border-[#E1E4E8] flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#1B2430]">
            <Users className="w-4 h-4 text-[#1E3A5F]" />
            Authorized Members ({members.length} / {settings.max_authorized_members || 8})
          </div>
          <span className="badge bg-[#F2F7F4] text-[#1E5C3A] border-[#CBE0D3]">Hard Cap Enforced</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-[#F9FAFB] text-left uppercase tracking-wider text-[#5B6472] border-b border-[#E1E4E8]">
              <tr>
                <th className="px-4 py-2.5">Member ID</th>
                <th className="px-4 py-2.5">Name</th>
                <th className="px-4 py-2.5">Role</th>
                <th className="px-4 py-2.5">Department</th>
                <th className="px-4 py-2.5">Last Sign-In</th>
                <th className="px-4 py-2.5">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EFF1F4]">
              {members.map((m) => (
                <tr key={m.member_id} className={m.member_id === current?.member_id ? "bg-[#EEF2F7]/50" : ""}>
                  <td className="px-4 py-2.5 font-mono font-semibold text-[#1E3A5F]">
                    {m.member_id}
                    {m.member_id === current?.member_id && <span className="ml-2 text-[10px] text-[#5B6472] font-sans">(You)</span>}
                  </td>
                  <td className="px-4 py-2.5 font-medium text-[#1B2430]">{m.name}</td>
                  <td className="px-4 py-2.5 text-[#4B5563]">{m.role}</td>
                  <td className="px-4 py-2.5 text-[#4B5563]">{m.department}</td>
                  <td className="px-4 py-2.5 font-mono text-[#5B6472]">{m.last_login_at || "Never"}</td>
                  <td className="px-4 py-2.5">
                    <span className="badge bg-[#F2F7F4] text-[#1E5C3A] border-[#CBE0D3]">
                      {m.is_active ? "ACTIVE" : "DISABLED"}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="px-5 py-2.5 bg-[#F9FAFB] border-t border-[#E1E4E8] text-[11px] text-[#5B6472]">
          Public self-registration is disabled. Passwords are stored exclusively as salted PBKDF2-HMAC-SHA256 hashes (210,000 iterations) and are never exposed via API.
        </div>
      </div>

      {/* System Controls */}
      <div className="card p-5 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-[#1B2430]">
          <ShieldCheck className="w-4 h-4 text-[#1E5C3A]" /> System Security &amp; Runtime Controls
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <div className="rounded-md border border-[#E1E4E8] bg-[#F9FAFB] p-3">
            <div className="text-[#5B6472]">Environment</div>
            <div className="font-semibold text-[#1B2430] mt-0.5">{settings.safety_banner}</div>
          </div>
          <div className="rounded-md border border-[#E1E4E8] bg-[#F9FAFB] p-3">
            <div className="text-[#5B6472]">Analysis Engine</div>
            <div className="font-semibold text-[#1B2430] mt-0.5">{settings.llm?.mode_label}</div>
          </div>
          <div className="rounded-md border border-[#E1E4E8] bg-[#F9FAFB] p-3">
            <div className="text-[#5B6472]">Database Backend</div>
            <div className="font-semibold text-[#1B2430] mt-0.5">{settings.database_backend}</div>
          </div>
          <div className="rounded-md border border-[#E1E4E8] bg-[#F9FAFB] p-3">
            <div className="text-[#5B6472]">Identifier Masking</div>
            <div className="font-semibold text-[#1E5C3A] mt-0.5">{settings.mask_sensitive_identifiers ? "ENABLED" : "DISABLED"}</div>
          </div>
          <div className="rounded-md border border-[#E1E4E8] bg-[#F9FAFB] p-3">
            <div className="text-[#5B6472]">Local Tesseract OCR</div>
            <div className="font-semibold text-[#1B2430] mt-0.5">{settings.ocr_tesseract_available ? "Detected & Active" : "Not installed (office/CSV/PDF + Pillow preprocessing active)"}</div>
          </div>
          <div className="rounded-md border border-[#E1E4E8] bg-[#F9FAFB] p-3">
            <div className="text-[#5B6472]">Max Upload Size</div>
            <div className="font-semibold text-[#1B2430] mt-0.5">{settings.max_upload_size_mb} MB per file</div>
          </div>
        </div>
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-wider text-[#5B6472] mb-2">Permitted Upload Extensions</div>
          <div className="flex flex-wrap gap-1.5">
            {settings.allowed_extensions.map((ext: string) => (
              <span key={ext} className="font-mono text-[11px] bg-[#F3F4F6] border border-[#E1E4E8] text-[#344054] rounded px-2 py-0.5">{ext}</span>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
