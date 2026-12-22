import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, getAuthToken, onUnauthorized, setAuthToken } from "../api/client";
import type { Borrower, NavPage } from "../types/domain";

export interface AuthMember {
  member_id: string;
  name: string;
  role: string;
  department: string;
  last_login_at?: string;
  expires_at?: string;
}

interface ToastItem {
  id: number;
  type: "success" | "error" | "info" | "warning";
  message: string;
}

interface AppContextValue {
  member: AuthMember | null;
  authChecked: boolean;
  signIn: (memberId: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  activePage: NavPage;
  setActivePage: (p: NavPage) => void;
  borrowers: Borrower[];
  selectedBorrowerId: string;
  setSelectedBorrowerId: (id: string) => void;
  selectedBorrower: Borrower | null;
  refreshBorrowers: () => Promise<void>;
  refreshKey: number;
  triggerRefresh: () => void;
  toast: (message: string, type?: ToastItem["type"]) => void;
  llmStatus: { mode_label?: string; live_llm_configured?: boolean } | null;
  globalSearch: string;
  setGlobalSearch: (s: string) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [member, setMember] = useState<AuthMember | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [activePage, setActivePage] = useState<NavPage>("overview");
  const [borrowers, setBorrowers] = useState<Borrower[]>([]);
  const [selectedBorrowerId, setSelectedBorrowerId] = useState<string>("BR-001");
  const [refreshKey, setRefreshKey] = useState<number>(0);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [llmStatus, setLlmStatus] = useState<{ mode_label?: string; live_llm_configured?: boolean } | null>(null);
  const [globalSearch, setGlobalSearch] = useState("");

  const toast = useCallback((message: string, type: ToastItem["type"] = "info") => {
    const id = Date.now() + Math.floor(Math.random() * 1000);
    setToasts((prev) => [...prev, { id, type, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4200);
  }, []);

  useEffect(() => {
    onUnauthorized(() => {
      setMember(null);
      setBorrowers([]);
    });
  }, []);

  // Validate existing session token on page reload
  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      setAuthChecked(true);
      return;
    }
    api.me()
      .then((m) => setMember(m))
      .catch(() => {
        setAuthToken(null);
        setMember(null);
      })
      .finally(() => setAuthChecked(true));
  }, []);

  const refreshBorrowers = useCallback(async () => {
    if (!member) return;
    try {
      const list = await api.listBorrowers({ include_archived: false });
      setBorrowers(list);
      if (list.length > 0 && !list.some((b) => b.borrower_id === selectedBorrowerId)) {
        setSelectedBorrowerId(list[0].borrower_id);
      }
    } catch (err) {
      toast(`Unable to load borrower records: ${(err as Error).message}`, "error");
    }
  }, [member, selectedBorrowerId, toast]);

  const triggerRefresh = useCallback(() => {
    setRefreshKey((k) => k + 1);
    void refreshBorrowers();
  }, [refreshBorrowers]);

  useEffect(() => {
    if (!member) return;
    void refreshBorrowers();
    api.health().then((h) => setLlmStatus(h.llm)).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [member]);

  const signIn = async (memberId: string, password: string) => {
    const res = await api.login(memberId, password);
    setAuthToken(res.access_token);
    setMember(res.member);
    setActivePage("overview");
    toast(`Signed in as ${res.member.member_id} — ${res.member.name}`, "success");
  };

  const signOut = async () => {
    try {
      await api.logout();
    } catch {
      // ignore if token already expired
    }
    setAuthToken(null);
    setMember(null);
    setBorrowers([]);
    setActivePage("overview");
  };

  const selectedBorrower = borrowers.find((b) => b.borrower_id === selectedBorrowerId) || null;

  return (
    <AppContext.Provider
      value={{
        member,
        authChecked,
        signIn,
        signOut,
        activePage,
        setActivePage,
        borrowers,
        selectedBorrowerId,
        setSelectedBorrowerId,
        selectedBorrower,
        refreshBorrowers,
        refreshKey,
        triggerRefresh,
        toast,
        llmStatus,
        globalSearch,
        setGlobalSearch,
      }}
    >
      {children}
      <div className="fixed bottom-4 left-6 z-50 flex flex-col gap-2 max-w-sm">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`rounded-md border px-3.5 py-2.5 text-xs font-medium shadow-sm ${
              t.type === "success"
                ? "bg-[#F2F7F4] border-[#B8D4C2] text-[#1E5C3A]"
                : t.type === "error"
                ? "bg-[#FAF2F2] border-[#E5C9C9] text-[#8A2C2C]"
                : t.type === "warning"
                ? "bg-[#FAF6EE] border-[#E8DAC0] text-[#7A5518]"
                : "bg-white border-[#D0D5DD] text-[#1B2430]"
            }`}
          >
            {t.message}
          </div>
        ))}
      </div>
    </AppContext.Provider>
  );
};

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
