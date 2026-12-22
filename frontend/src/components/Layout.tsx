import React from "react";
import {
  LayoutDashboard,
  Users,
  UserPlus,
  Upload,
  ScanText,
  Languages,
  Tags,
  GitCompareArrows,
  Wallet,
  CalendarRange,
  Building2,
  AlertTriangle,
  MessageSquareText,
  Cpu,
  BookOpen,
  SlidersHorizontal,
  FileDown,
  History,
  CheckSquare,
  Settings,
  LogOut,
  Play,
  ShieldCheck,
} from "lucide-react";
import { useApp } from "../context/AppContext";
import type { NavPage } from "../types/domain";
import { api } from "../api/client";
import { statusColorClass } from "../utils/format";
import { AssistantChatbot } from "./AssistantChatbot";

const NAV_GROUPS: Array<{ title: string; items: Array<{ id: NavPage; label: string; icon: React.FC<{ className?: string }> }> }> = [
  {
    title: "Directory",
    items: [
      { id: "overview", label: "Overview", icon: LayoutDashboard },
      { id: "borrowers", label: "Borrower Registry", icon: Users },
      { id: "register", label: "Register Borrower", icon: UserPlus },
    ],
  },
  {
    title: "Document Intake",
    items: [
      { id: "upload", label: "Document Upload", icon: Upload },
      { id: "ocr", label: "OCR & Extraction", icon: ScanText },
      { id: "multilingual", label: "Language Review", icon: Languages },
    ],
  },
  {
    title: "Financial Review",
    items: [
      { id: "classification", label: "Transaction Ledger", icon: Tags },
      { id: "reconciliation", label: "Reconciliation", icon: GitCompareArrows },
      { id: "cashflow", label: "Cash Flow", icon: Wallet },
      { id: "seasonality", label: "Seasonality", icon: CalendarRange },
      { id: "profile", label: "Activity Profile", icon: Building2 },
      { id: "gaps", label: "Evidence Exceptions", icon: AlertTriangle },
    ],
  },
  {
    title: "Review Tools",
    items: [
      { id: "queries", label: "Officer Queries", icon: MessageSquareText },
      { id: "agents", label: "Processing Log", icon: Cpu },
      { id: "knowledge", label: "Policy Library", icon: BookOpen },
      { id: "scenarios", label: "Scenario Check", icon: SlidersHorizontal },
    ],
  },
  {
    title: "Compliance",
    items: [
      { id: "reports", label: "Reports & Export", icon: FileDown },
      { id: "audit", label: "Audit Trail", icon: History },
      { id: "eval", label: "Verification Suite", icon: CheckSquare },
      { id: "settings", label: "Security & Access", icon: Settings },
    ],
  },
];

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const {
    member,
    signOut,
    activePage,
    setActivePage,
    borrowers,
    selectedBorrowerId,
    setSelectedBorrowerId,
    selectedBorrower,
    triggerRefresh,
    toast,
  } = useApp();
  const [running, setRunning] = React.useState(false);

  const runAgents = async () => {
    if (!selectedBorrowerId) return;
    setRunning(true);
    try {
      const res = await api.runPipeline(selectedBorrowerId, true);
      toast(`Analysis completed for ${res.borrower_id} (${res.reconciliation_status}, ${res.officer_questions} open queries).`, "success");
      triggerRefresh();
    } catch (e) {
      toast(`Processing error: ${(e as Error).message}`, "error");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="min-h-screen flex bg-[#F6F7F9] text-[#1B2430]">
      {/* Clean Light Institutional Sidebar */}
      <aside className="w-60 shrink-0 bg-white border-r border-[#E1E4E8] flex flex-col sticky top-0 h-screen">
        {/* Brand Header */}
        <div className="px-4 py-4 border-b border-[#E1E4E8] flex items-center gap-2.5">
          <div className="h-8 w-8 rounded bg-[#1E3A5F] flex items-center justify-center text-white text-xs font-bold tracking-tight shrink-0">
            RF
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold text-[#1B2430] leading-tight truncate">RuralFin Desk</div>
            <div className="text-[10px] uppercase tracking-wider text-[#6B7280] truncate">Cooperative Bank Portal</div>
          </div>
        </div>

        {/* Navigation Links */}
        <nav className="flex-1 overflow-y-auto px-2 py-3 space-y-4">
          {NAV_GROUPS.map((group) => (
            <div key={group.title}>
              <div className="px-2.5 mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#8A94A6]">
                {group.title}
              </div>
              <div className="space-y-0.5">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const active = activePage === item.id;
                  return (
                    <button
                      key={item.id}
                      onClick={() => setActivePage(item.id)}
                      className={`w-full flex items-center gap-2.5 rounded px-2.5 py-1.5 text-left text-[13px] transition border-l-2 ${
                        active
                          ? "border-[#1E3A5F] bg-[#EEF2F7] text-[#1E3A5F] font-semibold"
                          : "border-transparent text-[#4B5563] hover:bg-[#F5F6F8] hover:text-[#1B2430] font-medium"
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5 shrink-0 opacity-80" />
                      <span className="truncate">{item.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* Signed-in Member Footer */}
        <div className="p-3 border-t border-[#E1E4E8] bg-[#F9FAFB] space-y-2">
          {member && (
            <div className="text-xs">
              <div className="flex items-center gap-1.5 font-semibold text-[#1B2430] truncate">
                <ShieldCheck className="w-3.5 h-3.5 text-[#1E5C3A] shrink-0" />
                <span className="truncate">{member.name}</span>
              </div>
              <div className="text-[11px] text-[#5B6472] font-mono mt-0.5">
                {member.member_id} · {member.role}
              </div>
            </div>
          )}
          <button
            onClick={() => void signOut()}
            className="w-full btn-secondary py-1.5 text-xs justify-center"
          >
            <LogOut className="w-3.5 h-3.5" /> Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Subtle Compliance Strip */}
        <div className="bg-[#F9FAFB] border-b border-[#E1E4E8] px-6 py-1.5 flex items-center justify-between text-[11px] text-[#5B6472]">
          <span className="font-semibold tracking-wide text-[#344054]">
            SIMULATED ENVIRONMENT – FICTIONAL DATA ONLY
          </span>
          <span className="hidden md:inline">
            Authorized Personnel Only (8 Registered Members) · Evidence review support — officers retain lending authority
          </span>
        </div>

        {/* Clean Institutional Topbar */}
        <header className="bg-white border-b border-[#E1E4E8] px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 sticky top-0 z-20">
          <div className="flex items-center gap-3 min-w-0">
            <label className="text-[11px] font-semibold uppercase tracking-wider text-[#6B7280] whitespace-nowrap">
              Borrower File
            </label>
            <select
              value={selectedBorrowerId}
              onChange={(e) => {
                setSelectedBorrowerId(e.target.value);
                toast(`Switched active file to ${e.target.value}`, "info");
              }}
              className="rounded-md border border-[#D0D5DD] bg-white px-3 py-1.5 text-xs font-medium text-[#1B2430] focus:border-[#1E3A5F] focus:outline-none min-w-[260px]"
            >
              {borrowers.map((b) => (
                <option key={b.borrower_id} value={b.borrower_id}>
                  {b.borrower_id} — {b.name} ({b.occupation})
                </option>
              ))}
            </select>
            {selectedBorrower && (
              <span className={`badge ${statusColorClass(selectedBorrower.case_status)}`}>
                {selectedBorrower.case_status}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <button onClick={runAgents} disabled={running || !selectedBorrowerId} className="btn-primary">
              <Play className="w-3 h-3" />
              {running ? "Processing…" : "Re-run Analysis"}
            </button>
          </div>
        </header>

        <main className="flex-1 p-6 overflow-x-hidden">{children}</main>
      </div>
      <AssistantChatbot />
    </div>
  );
};
