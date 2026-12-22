import React, { useState } from "react";
import { Lock, Shield, Eye, EyeOff } from "lucide-react";
import { useApp } from "../context/AppContext";

export const LoginPage: React.FC = () => {
  const { signIn } = useApp();
  const [memberId, setMemberId] = useState("");
  const [password, setPassword] = useState("");
  const [showPwd, setShowPwd] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (!memberId.trim() || !password) {
      setError("Enter both your authorized Member ID and password.");
      return;
    }
    setSubmitting(true);
    try {
      await signIn(memberId.trim().toUpperCase(), password);
    } catch (err) {
      setError((err as Error).message || "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F6F7F9] flex flex-col">
      {/* Top Institutional Bar */}
      <header className="bg-white border-b border-[#E1E4E8] px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="h-8 w-8 rounded bg-[#1E3A5F] flex items-center justify-center text-white text-xs font-bold tracking-tight">
            RF
          </div>
          <div>
            <div className="text-sm font-semibold text-[#1B2430] leading-tight">
              Cooperative Urban Bank — RuralFin Desk
            </div>
            <div className="text-[11px] text-[#5B6472]">
              Borrower Financial Evidence &amp; Review Portal
            </div>
          </div>
        </div>
        <div className="text-[11px] font-medium text-[#5B6472] border border-[#E1E4E8] bg-[#F6F7F9] rounded px-2.5 py-1">
          Restricted Access · 8 Authorized Members
        </div>
      </header>

      {/* Centered Clean Sign-In Card */}
      <main className="flex-1 flex items-center justify-center px-4 py-12">
        <div className="w-full max-w-[420px] bg-white border border-[#E1E4E8] rounded-md shadow-[0_2px_8px_rgba(16,24,40,0.04)] overflow-hidden">
          <div className="px-7 pt-7 pb-5 border-b border-[#EFF1F4]">
            <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#1E3A5F] mb-2">
              <Shield className="w-3.5 h-3.5" />
              Authorized Officer Sign-In
            </div>
            <h1 className="text-xl font-semibold text-[#1B2430]">Sign in to your account</h1>
            <p className="text-xs text-[#5B6472] mt-1 leading-relaxed">
              Access is strictly limited to the 8 pre-registered bank personnel. Public registration is disabled.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="px-7 py-6 space-y-4">
            {error && (
              <div className="rounded-md border border-[#E5C9C9] bg-[#FAF2F2] px-3 py-2 text-xs font-medium text-[#8A2C2C]">
                {error}
              </div>
            )}

            <div>
              <label htmlFor="memberId" className="label">Member ID</label>
              <input
                id="memberId"
                autoComplete="username"
                className="input font-mono uppercase"
                placeholder="e.g. RF-MEM-01"
                value={memberId}
                onChange={(e) => setMemberId(e.target.value)}
                required
              />
            </div>

            <div>
              <label htmlFor="password" className="label">Password</label>
              <div className="relative">
                <input
                  id="password"
                  type={showPwd ? "text" : "password"}
                  autoComplete="current-password"
                  className="input pr-10"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPwd((v) => !v)}
                  aria-label={showPwd ? "Hide password" : "Show password"}
                  className="absolute right-2.5 top-2.5 text-[#6B7280] hover:text-[#1B2430]"
                >
                  {showPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="btn-primary w-full py-2.5 text-sm"
            >
              <Lock className="w-3.5 h-3.5" />
              {submitting ? "Verifying credentials…" : "Sign In Securely"}
            </button>
          </form>

          <div className="px-7 py-4 bg-[#F9FAFB] border-t border-[#EFF1F4] text-[11px] text-[#5B6472] space-y-1">
            <div className="font-medium text-[#344054]">Security Controls Active</div>
            <div>Salted PBKDF2-SHA256 verification · 24h revocable sessions · Automatic lock after 5 failed attempts · Full sign-in audit logging.</div>
          </div>
        </div>
      </main>

      <footer className="border-t border-[#E1E4E8] bg-white px-6 py-3 text-center text-[11px] text-[#6B7280]">
        SIMULATED ENVIRONMENT – FICTIONAL DATA ONLY · Decision-support portal for evidence review. Officers retain full responsibility for all lending decisions.
      </footer>
    </div>
  );
};
